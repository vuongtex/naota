"""When the phone may buzz, the twice-daily digest, and learning from taps."""
from __future__ import annotations

import secrets
import time
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, tzinfo
from pathlib import Path
from typing import Callable

from .rules import (ANSWER_SIG, DAY, GROUPS, HOUR, ID_BYTES, LABEL_LENGTH, MAX_KEYS, BadValue,
                    NotFound)
from .store import JsonFile, is_number, keep_newest, log, number, section
from .words import Say, digest_text

DEFAULT_BUDGET, MAX_BUDGET = 8, 50  # 0 is stored for "no limit"
DIGEST_TIMES = ("11:30", "17:30")
SLOT_FORMAT = "%Y-%m-%d %H:%M"
ANSWER_GAP = 10 * 60
LEARN_RINGS = 5  # this many latest rings, none opened: propose a mute
LEARN_RATE = 5   # or fewer than one ring in this many opened (under 20%)
STATS_DAYS, LEAST_COUNT = 7, 3
URGENT_REASONS = ("error", "money", "customer", "question", "deadline")
# How the numbers below were found: thu_con_so.py.
STALE = 24 * HOUR  # a notice held after the evening slot is still in the next noon digest
IGNORED_AFTER = 24 * HOUR  # as released
LEARN_FLOOR = 10  # rings before the rate is looked at; as released
LEAST_RINGS = 3  # as released
TRUST_MIN, TRUST_RUNS = 5, 8  # judged from the sixth run, as released
MAX_SENT = 1008
ANSWER_KEY, DIGEST_KEY, TEST_KEY = f"answer|{ANSWER_SIG}", "digest", "test"


@dataclass(frozen=True)
class Ring:
    ok: bool
    nid: str = ""     # id for POST /push/engage
    reason: str = ""  # "budget", or "repeat" for a chat that rang moments ago


@dataclass(frozen=True)
class Digest:
    nid: str
    title: str
    body: str
    slot: str


def _clean(raw: dict) -> dict:
    day, digest = section(raw, "day", dict), section(raw, "digest", dict)
    sent = [{**e, "id": str(e["id"]), "ev": e.get("ev") if e.get("ev") in ("open", "close") else "",
             **{name: str(e.get(name) or "") for name in ("kind", "label", "sid", "level")}}
            for e in section(raw, "sent", list)
            if isinstance(e, dict) and e.get("id") and is_number(e.get("ts"))
            and isinstance(e.get("key"), str)]
    queue = [{**e, "id": str(e.get("id") or "")} for e in section(digest, "queue", list)
             if isinstance(e, dict) and is_number(e.get("ts")) and e.get("group") in GROUPS]
    return {
        "version": raw.get("version", 1), "sent": sent[-MAX_SENT:],
        "day": {"date": str(day.get("date") or ""), "count": int(number(day.get("count")))},
        "digest": {"queue": queue[-MAX_KEYS:], "last_slot": section(digest, "last_slot", str)},
        "act": {k: [n for n in v if n in (0, 1)][-TRUST_RUNS:]
                for k, v in section(raw, "act", dict).items() if isinstance(v, list)},
        **{name: {k: v for k, v in section(raw, name, dict).items() if is_number(v)}
           for name in ("chat_last", "learned")}}


def _carry(data: dict, extra: dict) -> None:
    day, more = data["day"], extra["day"]
    if more["date"]:
        same = day["date"] == more["date"]
        data["day"] = {**more, "count": more["count"] + (day["count"] if same else 0)}
    data["sent"] = (data["sent"] + extra["sent"])[-MAX_SENT:]
    data["chat_last"].update(extra["chat_last"])
    data["learned"].update(extra["learned"])
    data["digest"]["queue"] += extra["digest"]["queue"]
    data["digest"]["last_slot"] = extra["digest"]["last_slot"] or data["digest"]["last_slot"]
    for job, runs in extra["act"].items():
        data["act"][job] = (data["act"].pop(job, []) + runs)[-TRUST_RUNS:]


class Phone:
    """Owns push_policy.json. Create one per state folder and share it between threads.

    state_dir: folder of the state files.
    settings:  (name) -> value or None, for "push.daily_budget" and "push.digest".
    timezone:  () -> tzinfo of the owner.
    say:       (Vietnamese, English) -> the sentence for the interface.
    is_read:   (kind, sid, rung_at) -> True when the owner read it somewhere after `rung_at`
               (seconds since the epoch); `kind` and `sid` as given to ring().
    clock:     () -> seconds since the epoch.
    """

    def __init__(self, state_dir: str | Path, settings: Callable[[str], object],
                 timezone: Callable[[], tzinfo], say: Say,
                 is_read: Callable[[str, str, float], bool] = lambda kind, sid, rung_at: False,
                 clock: Callable[[], float] = time.time):
        self._file = JsonFile(Path(state_dir) / "push_policy.json", _clean, _carry)
        self._settings, self._timezone, self._say = settings, timezone, say
        self._ask_read, self._clock = is_read, clock

    def _local(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), self._timezone())

    def _today(self) -> str:
        return self._local().date().isoformat()

    def _budget(self) -> int:
        raw = self._settings("push.daily_budget")
        if isinstance(raw, float) and raw.is_integer():
            raw = int(raw)
        text = "" if isinstance(raw, bool) else str(raw).strip()
        # Anything that is not a whole number the settings page could have saved falls back
        # to the default, never to "no limit".
        if text.isdecimal() and len(text) <= len(str(MAX_BUDGET)) and int(text) <= MAX_BUDGET:
            return int(text)
        return DEFAULT_BUDGET

    def _digest_on(self) -> bool:
        return self._settings("push.digest") != "off"

    def _is_read(self, entry: dict) -> bool:
        sid = entry["sid"]
        try:
            return bool(sid) and bool(self._ask_read(entry["kind"], sid, entry["ts"]))
        except Exception:
            log.exception("cannot tell whether %s was read", sid)
            return False

    # Buzzing

    def refusal(self, level: str = "important", kind: str = "bell", sid: str = "") -> str:
        """Asks, without recording anything, whether the phone may buzz now.

        "" for yes, "budget", or "repeat" for a chat that rang moments ago. Ask before storing
        a message: one refused for lack of budget is stored as filtered, with no red dot.
        """
        budget, today = self._budget(), self._today()
        with self._file.lock:
            return self._refuse(self._file.data(), level, kind, sid, budget, today)

    def _refuse(self, data: dict, level: str, kind: str, sid: str, budget: int,
                today: str) -> str:
        if kind == "answer" and (
                0 <= int(self._clock()) - data["chat_last"].get(sid, -ANSWER_GAP) < ANSWER_GAP):
            return "repeat"
        spent = data["day"]["count"] if data["day"]["date"] == today else 0
        # The digest tells what the budget held back, so the budget cannot hold it back too.
        free = level == "urgent" or kind == "digest"
        return "budget" if budget and spent >= budget and not free else ""

    def ring(self, key: str, title: str, level: str = "important", kind: str = "bell",
             sid: str = "") -> Ring:
        """Records one buzz and gives its id. Call it only when a push is about to go out.

        `sid` is the inbox message, or the chat for kind "answer". The answer may still be no,
        when another thread used up the budget; the message then goes to the digest by itself.
        """
        if kind == "answer":
            key = ANSWER_KEY
        budget, today = self._budget(), self._today()
        now = int(self._clock())
        with self._file.lock:
            data = self._file.data()
            refused = key != TEST_KEY and self._refuse(data, level, kind, sid, budget, today)
            if refused:
                if refused == "budget":
                    self.hold(sid, key.partition("|")[0], title, level, refused)
                return Ring(False, reason=refused)
            if data["day"]["date"] != today:
                data["day"] = {"date": today, "count": 0}
            if key != TEST_KEY:
                data["day"]["count"] += 1
            if kind == "answer":
                chats = {chat: ts for chat, ts in data["chat_last"].items()
                         if 0 <= now - ts < ANSWER_GAP}
                data["chat_last"] = {**chats, sid: now}
                keep_newest(data["chat_last"], MAX_KEYS)
            nid = secrets.token_hex(ID_BYTES)
            entry = {"id": nid, "ts": now, "key": key, "kind": kind,
                     "label": str(title or "")[:LABEL_LENGTH], "sid": sid, "level": level,
                     "ev": "", "ev_ts": 0}
            data["sent"] = (data["sent"] + [entry])[-MAX_SENT:]
            self._file.save()
            return Ring(True, nid)

    def engage(self, nid: str, event: str) -> None:
        """The browser says the owner tapped ("open") or swiped away ("close")."""
        if event not in ("open", "close"):
            raise BadValue(f"unknown event: {event}")
        with self._file.lock:
            entry = next((e for e in self._file.data()["sent"] if e["id"] == nid), None)
            if entry is None:
                raise NotFound(f"no such push: {nid}")
            if entry["ev"] not in ("open", event):
                entry.update(ev=event, ev_ts=int(self._clock()))
                self._file.save()

    # Digest

    def hold(self, sid: str, group: str, title: str, level: str, reason: str) -> bool:
        """Queues a message that did not buzz, if the digest should mention it.

        Kinds the owner filtered on purpose stay out, and chat answers wait in their chat.
        """
        if (level != "important" or reason not in ("mode", "repeat", "budget")
                or group not in GROUPS or group == "answer" or not self._digest_on()):
            return False
        now = int(self._clock())
        with self._file.lock:
            digest = self._file.data()["digest"]
            queue = [e for e in digest["queue"] if now - e["ts"] < STALE]
            if sid and any(e["id"] == sid for e in queue):
                return False
            queue.append({"id": sid, "group": group, "title": str(title or "")[:LABEL_LENGTH],
                          "ts": now})
            digest["queue"] = queue[-MAX_KEYS:]
            self._file.save()
            return True

    def digest(self, can_push: bool) -> Digest | None:
        """Call every minute or so, and at start. Returns the digest to send, once per slot.

        `can_push`: some device takes notifications. Without one the slot passes, together
        with what waited for it. A digest that is returned has been recorded as a ring.
        """
        local, now = self._local(), self._clock()
        slot = self._last_slot(local)
        if slot is None:  # yesterday's slots are not made up for on a new day
            return None
        name = slot.strftime(SLOT_FORMAT)
        with self._file.lock:
            state = self._file.data()["digest"]
            # A stored slot later than now comes from a wrong clock or another time zone.
            if name <= state["last_slot"] <= local.strftime(SLOT_FORMAT):
                return None
            cut = slot.timestamp()
            ready = [e for e in state["queue"] if e["ts"] <= cut and now - e["ts"] < STALE]
            state["queue"] = [e for e in state["queue"] if e["ts"] > cut]
            state["last_slot"] = name
            self._file.save()
        if not (ready and can_push and self._digest_on()):
            return None
        # Filtered messages are stored as read, so that mark says nothing here (H17).
        groups = {entry["id"] or place: entry["group"] for place, entry in enumerate(ready)}
        title, body = digest_text(Counter(groups.values()), self._say)
        return Digest(self.ring(DIGEST_KEY, title, kind="digest").nid, title, body, name)

    @staticmethod
    def _last_slot(local: datetime) -> datetime | None:
        slots = [local.replace(hour=int(at[:2]), minute=int(at[3:]), second=0, microsecond=0)
                 for at in DIGEST_TIMES]
        return max((slot for slot in slots if slot <= local), default=None)

    # Learning from taps

    def suggest_mutes(self) -> list[dict]:
        """Kinds the owner hardly ever opens: [{key, label, sent, opened, reason}].

        Either the latest LEARN_RINGS rings went unopened, or fewer than one in LEARN_RATE of
        all its rings was opened. Call it every hour and after each "close" given to engage();
        the caller sets the rule and tells the owner. Only rings after the latest proposal of
        a kind count. `is_read` is asked outside the lock, since it is somebody else's code.
        """
        now = int(self._clock())
        with self._file.lock:
            data = self._file.data()
            learned = dict(data["learned"])
            kinds: dict[str, list[dict]] = {}
            for entry in reversed(data["sent"]):
                if (entry["level"] != "urgent" and entry["key"] not in (DIGEST_KEY, TEST_KEY)
                        and entry["ts"] > learned.get(entry["key"], 0)
                        and (entry["ev"] or now - entry["ts"] >= IGNORED_AFTER)):
                    kinds.setdefault(entry["key"], []).append(dict(entry))
        found = []
        for key, entries in kinds.items():
            if len(entries) < LEARN_RINGS:
                continue
            # Newest first. Read on another device is neither opened nor ignored: left out.
            taps = [entry["ev"] == "open" for entry in entries if entry["ev"] == "open"
                    or not self._is_read(entry)]
            sent, opened = len(taps), sum(taps)
            if sent >= LEARN_RINGS and not any(taps[:LEARN_RINGS]):
                sent, opened = LEARN_RINGS, 0
            elif sent < LEARN_FLOOR or opened * LEARN_RATE >= sent:
                continue
            found.append({"key": key, "label": entries[0]["label"], "sent": sent,
                          "opened": opened,
                          "reason": f"{'unopened' if opened or sent > LEARN_RINGS else 'streak'}:{sent}:{opened}"})
        if not found:
            return []
        with self._file.lock:
            data = self._file.data()
            # Another thread may have proposed the same kind meanwhile.
            found = [f for f in found if data["learned"].get(f["key"]) == learned.get(f["key"])]
            # A date is needed as long as there are rings before it, which bounds the table.
            rung = {entry["key"] for entry in data["sent"]}
            data["learned"] = {**{key: ts for key, ts in data["learned"].items() if key in rung},
                               **{f["key"]: now for f in found}}
            self._file.save()
        return found

    # Urgent claims

    def judge_claim(self, job: str, claims_urgent: bool, reason: str = "") -> str:
        """Call at the end of every run of a background job, claiming or not.

        Returns "urgent" when the claim is believed, otherwise "important". A job that calls
        most of its runs urgent tells nothing apart any more, so it loses belief.
        """
        with self._file.lock:
            data = self._file.data()
            past = data["act"].pop(job, [])
            data["act"][job] = (past + [int(bool(claims_urgent))])[-TRUST_RUNS:]
            keep_newest(data["act"], MAX_KEYS)
            self._file.save()
        recent = (past + [1])[-TRUST_RUNS:]  # this claim counts too, as released
        trusted = len(recent) <= TRUST_MIN or sum(recent) * 2 <= len(recent)
        believed = claims_urgent and reason in URGENT_REASONS and trusted
        return "urgent" if believed else "important"

    # Figures

    def stats(self) -> dict:
        """The answer of GET /push/stats."""
        now, today = self._clock(), self._today()
        kinds: dict[str, dict] = {}
        with self._file.lock:
            data = self._file.data()
            for entry in data["sent"]:
                if now - entry["ts"] >= STATS_DAYS * DAY or entry["key"] == TEST_KEY:
                    continue
                row = kinds.setdefault(entry["key"], {"key": entry["key"], "label": "",
                                                      "sent": 0, "opened": 0})
                row["label"] = entry["label"]
                row["sent"] += 1
                row["opened"] += entry["ev"] == "open"
            count = data["day"]["count"] if data["day"]["date"] == today else 0
        sent = sum(row["sent"] for row in kinds.values())
        opened = sum(row["opened"] for row in kinds.values())
        least = [row for row in kinds.values() if row["key"] != DIGEST_KEY
                 and row["sent"] >= LEAST_RINGS]
        least.sort(key=lambda row: (row["opened"] / row["sent"], -row["sent"]))
        return {"days": STATS_DAYS, "sent": sent, "opened": opened,
                "open_rate": opened / sent if sent else 0, "today": count,
                "budget": self._budget(), "digest": self._digest_on(),
                "digest_times": list(DIGEST_TIMES), "least_opened": least[:LEAST_COUNT]}
