"""Which notices ring in the bell, and how the owner and NAOTA change that."""
from __future__ import annotations

import re
import secrets
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Mapping

from .store import JsonFile, is_number, keep_newest, log, number, section
from .words import GROUP_NAMES, Say, describe, group_name

GROUPS = tuple(GROUP_NAMES)
LEVELS = ("info", "important", "urgent")
MODES = ("all", "important", "urgent", "off")  # loudest first
RULES = ("mute", "always")
DEFAULT_MODE = "urgent"
OWN_DEFAULTS = {"suggest": "important", "answer": "all", "update": "all"}
SOURCE_GROUPS = {
    "reminder": "reminder", "mytask": "reminder",
    "job": "job", "webhook": "job", "github": "job", "goal": "job", "loop": "job",
    "watch": "connection", "engine": "connection", "connections": "connection",
    "zalo": "connection", "pulse": "agent", "resonance": "agent", "team": "team",
    "incident": "incident", "chatbot": "chatbot", "reply-policy": "chatbot",
    "zalo-group": "chatbot", "cost": "cost", "store": "update",
}
RESULT_KINDS = ("answer", "report")  # of the message itself; or its job is a "task"
ANSWER_SIG = "chat answer"
SIG_LENGTH = 100

HOUR, DAY = 3600, 86400
REPEAT_LIMIT, REPEAT_WINDOW = 3, 6 * HOUR
# How the numbers below were found: thu_con_so.py.
FEELINGS = {"like": 1, "love": 1, "wow": 1, "haha": 0, "sad": -1, "angry": -1}
BUTTONS = {"needed": 2, "not_needed": -2}
SHIFT_SCORE = 7  # four button presses, or seven feelings
FEEDBACK_WINDOW = 22 * DAY
MAX_KEYS, MAX_FEEDBACK, MAX_CHANGES = 1440, 1100, 80
LABEL_LENGTH = 100
ID_BYTES = 7


class BadValue(ValueError):
    """Unknown group, mode, rule or reaction: HTTP 400."""


class NotFound(LookupError):
    """The change is gone or already undone: HTTP 404."""


@dataclass(frozen=True)
class Notice:
    """What a sender knows. Everything but the title may be left out."""
    title: str
    group: str = ""
    level: str = ""
    source: str = ""
    kind: str = ""    # one of RESULT_KINDS marks the result of a job
    job_kind: str = ""  # kind of the job the message came with; "task" marks a result too
    status: str = ""  # "hoi": the job is waiting for the owner
    dedupe: str = ""  # "ask:..." is a question too
    silent: bool = False


@dataclass(frozen=True)
class Verdict:
    action: str  # ring, filter (kept, silent) or drop (not kept)
    reason: str  # off, mode, muted, always, repeat or ""
    group: str
    level: str
    sig: str

    @property
    def key(self) -> str:
        return f"{self.group}|{self.sig}"


def _plain(title: str) -> str:
    text = re.sub(r"https?://\S+", " ", str(title or "").lower())
    text = re.sub(r"\b[0-9a-f]{6,}\b", "#", text)
    text = re.sub(r"\d+", "#", text)
    text = re.sub(r"[^\w#' ]", " ", text)
    return " ".join(text.split())


def signature(title: str) -> str:
    """The saved rules of customers hang on this exact recipe: do not tidy it."""
    return _plain(title)[:SIG_LENGTH]


def group_of(notice: Notice) -> str:
    if notice.group in GROUPS:
        return notice.group
    if notice.status == "hoi" or str(notice.dedupe or "").startswith("ask:"):
        return "question"
    if notice.source in SOURCE_GROUPS:
        return SOURCE_GROUPS[notice.source]
    is_result = notice.kind in RESULT_KINDS or notice.job_kind == "task"
    return "job" if is_result else "other"


def level_of(notice: Notice, group: str) -> str:
    if notice.level in LEVELS:
        return notice.level
    if group in ("reminder", "question"):
        return "urgent"
    return "info" if notice.silent else "important"


def notice_from(message: Mapping) -> Notice:
    return Notice(**{name: str(message.get(name) or "")
                     for name in ("title", "group", "level", "source", "kind", "job_kind",
                                  "status", "dedupe")},
                  silent=bool(message.get("silent")))


def kind_of(message: Mapping) -> tuple[str, str]:
    """(group, sig) of an inbox message; old messages carry neither, so work them out."""
    group = group_of(notice_from(message))
    sig = ANSWER_SIG if group == "answer" else signature(message.get("title") or "")
    return group, str(message.get("sig") or sig)


def _accented(text: str) -> str:
    """The words alone: no figures, times or punctuation, which people never retype exactly."""
    text = _plain(unicodedata.normalize("NFC", str(text or ""))).replace("'", " ")
    text = re.sub(r"#+(?:\s*(?:h|g|p|giờ|phút)(?![^\W\d_]))?", " ", text)
    return " ".join(text.split())


def words_of(text: str) -> str:
    """The same without accents: "huỷ", "hủy" and "huy" are one word to a reader."""
    plain = unicodedata.normalize("NFD", _accented(text).replace("đ", "d"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def find_message(text: str, messages: Iterable[Mapping]) -> Mapping | None:
    """The newest of `messages` (newest first) that has these words in its title or body.
    Accents are respected first, and ignored only when that finds nothing."""
    messages = list(messages)
    for form in (_accented, words_of):
        wanted = form(text)
        for message in messages if wanted else ():
            if any(wanted in form(message.get(part)) for part in ("title", "body")):
                return message
    return None


def _part(entry: Mapping, name: str, known: Mapping) -> str:
    value = entry.get(name)
    return value if isinstance(value, str) and value in known else ""


def score_of(entry: Mapping) -> int:
    """Worked out from `value` and `axis`; the `score` an earlier version stored is not used."""
    return (FEELINGS.get(_part(entry, "value", FEELINGS), 0)
            + BUTTONS.get(_part(entry, "axis", BUTTONS), 0))


def _author(entry: dict) -> str:
    # Unknown author: "core" is the reading under which urgent notices still ring.
    return entry["set_by"] if entry.get("set_by") in ("owner", "core", "default") else "core"


def _clean_change(entry) -> dict | None:
    if not (isinstance(entry, dict) and isinstance(entry.get("target"), str) and entry.get("id")):
        return None
    ends = entry.get("from"), entry.get("to")
    if entry.get("kind") == "kind":
        ends = tuple(end if end in RULES else "" for end in ends)
    elif entry.get("kind") != "group" or entry["target"] not in GROUPS or any(
            end not in MODES for end in ends):
        return None
    return {**entry, "id": str(entry["id"]), "ts": number(entry.get("ts")), "from": ends[0],
            "to": ends[1], "label": str(entry.get("label") or ""),
            "reason": str(entry.get("reason") or ""), "undone": bool(entry.get("undone"))}


def _clean(raw: dict) -> dict:
    groups = {name: {**e, "set_by": _author(e), "since": number(e.get("since"))}
              for name, e in section(raw, "groups", dict).items()
              if name in GROUPS and isinstance(e, dict) and e.get("mode") in MODES}
    signatures = {key: {**e, "set_by": _author(e), "label": str(e.get("label") or ""),
                        "at": number(e.get("at"))}
                  for key, e in section(raw, "signatures", dict).items()
                  if isinstance(e, dict) and e.get("rule") in RULES}
    feedback = [{**e, "ts": number(e.get("ts"))} for e in section(raw, "feedback", list)
                if isinstance(e, dict) and e.get("group") in GROUPS
                and (_part(e, "value", FEELINGS) or _part(e, "axis", BUTTONS))]
    changes = [c for c in map(_clean_change, section(raw, "changes", list)) if c]
    loud = {key: [ts for ts in times if is_number(ts)]
            for key, times in section(raw, "loud", dict).items() if isinstance(times, list)}
    newest = sorted(loud, key=lambda key: max(loud[key], default=0))[-MAX_KEYS:]
    return {"version": raw.get("version", 1), "groups": groups, "signatures": signatures,
            "feedback": feedback[-MAX_FEEDBACK:], "changes": changes[-MAX_CHANGES:],
            "loud": {key: loud[key] for key in newest},
            "dropped": {k: int(number(v)) for k, v in section(raw, "dropped", dict).items()
                        if k in GROUPS}}


def _carry(data: dict, extra: dict) -> None:
    # On defaults only rings are counted: nothing is dropped, and orders are refused.
    for key, times in extra["loud"].items():
        data["loud"][key] = data["loud"].pop(key, []) + times


class RuleBook:
    """Owns notify_policy.json. Create one per state folder and share it between threads.

    state_dir: folder of the state files.
    say:       (Vietnamese, English) -> the sentence for the interface, asked every time.
    clock:     () -> seconds since the epoch.
    """

    def __init__(self, state_dir: str | Path, say: Say,
                 clock: Callable[[], float] = time.time):
        self._file = JsonFile(Path(state_dir) / "notify_policy.json", _clean, _carry)
        self._say = say
        self._clock = clock

    # Decision

    def decide(self, notice: Notice, record: bool = True) -> Verdict:
        """`record=False` asks without counting it as a ring or a drop."""
        group, level, sig, action, reason = "other", "important", "", "ring", ""
        try:
            group = group_of(notice)
            level = level_of(notice, group)
            sig = ANSWER_SIG if group == "answer" else signature(notice.title)
            with self._file.lock:
                data = self._file.data()
                action, reason = self._judge(data, group, level, sig)
                if record:
                    self._count(data, action, group, sig)
        except Exception:  # too much noise beats a missed customer
            log.exception("notice rules failed, letting the notice ring")
        return Verdict(action, reason, group, level, sig)

    def _judge(self, data: dict, group: str, level: str, sig: str) -> tuple[str, str]:
        urgent = level == "urgent"
        mode, mode_by, _ = self._mode(data, group)
        rule = data["signatures"].get(f"{group}|{sig}", {})
        if mode == "off" and mode_by == "owner":
            return "drop", "off"
        if rule.get("rule") == "mute" and (not urgent or rule["set_by"] == "owner"):
            return "filter", "muted"
        always = rule.get("rule") == "always"
        if not urgent:
            # Off is NAOTA's own doing here: kept readable, never thrown away.
            if not always and mode != "all" and (
                    mode == "off" or LEVELS.index(level) < LEVELS.index(mode)):
                return "filter", "mode"
            # Chat answers share one key, and the phone paces them.
            if group != "answer" and (
                    len(self._recent_rings(data, f"{group}|{sig}")) >= REPEAT_LIMIT):
                return "filter", "repeat"
        return "ring", "always" if always else ""

    def _recent_rings(self, data: dict, key: str) -> list:
        now = self._clock()
        return [ts for ts in data["loud"].get(key, ()) if 0 <= now - ts < REPEAT_WINDOW]

    def _count(self, data: dict, action: str, group: str, sig: str) -> None:
        if action == "drop":
            data["dropped"][group] = data["dropped"].get(group, 0) + 1
        elif action == "ring" and group != "answer":
            key, loud = f"{group}|{sig}", data["loud"]
            times = self._recent_rings(data, key) + [int(self._clock())]
            loud.pop(key, None)
            for old in [k for k in loud if not self._recent_rings(data, k)]:
                del loud[old]
            loud[key] = times[-REPEAT_LIMIT:]
            keep_newest(loud, MAX_KEYS)
        else:
            return
        self._file.save()

    @staticmethod
    def _mode(data: dict, group: str) -> tuple[str, str, float]:
        entry = data["groups"].get(group)
        if entry:
            return entry["mode"], entry["set_by"], entry["since"]
        return OWN_DEFAULTS.get(group, DEFAULT_MODE), "default", 0

    # Changes

    def set_group(self, group: str, mode: str, by: str = "owner", reason: str = "") -> dict | None:
        """Returns the change with its `text`, or None when nothing changed."""
        if group not in GROUPS:
            raise BadValue(f"unknown group: {group}")
        if mode not in MODES:
            raise BadValue(f"unknown mode: {mode}")
        with self._file.lock:
            data = self._file.data(strict=True)
            return self._told(self._put_group(data, group, mode, by, reason))

    def set_rule(self, key: str, rule: str, label: str = "", by: str = "owner",
                 reason: str = "") -> dict | None:
        """`rule` is mute, always, or "" to remove it. NAOTA never overrides an owner's rule."""
        group, bar, _ = str(key or "").partition("|")
        if group not in GROUPS or not bar:
            raise BadValue(f"unknown kind of notice: {key}")
        if rule and rule not in RULES:
            raise BadValue(f"unknown rule: {rule}")
        with self._file.lock:
            data = self._file.data(strict=True)
            if by == "core" and data["signatures"].get(key, {}).get("set_by") == "owner":
                return None
            return self._told(self._put_rule(data, key, rule or "", label, by, reason))

    def clear_rules(self, text: str, reason: str = "") -> list[dict]:
        """Removes every special rule whose title matches `text`."""
        wanted = words_of(text)
        with self._file.lock:
            data = self._file.data(strict=True)
            hits = [key for key, entry in data["signatures"].items() if wanted and (
                wanted in words_of(entry["label"]) or wanted in words_of(key.partition("|")[2]))]
            return [self._told(self._put_rule(data, key, "", "", "owner", reason))
                    for key in hits]

    def undo(self, change_id: str) -> dict:
        with self._file.lock:
            data = self._file.data(strict=True)
            change = next((c for c in data["changes"] if c["id"] == str(change_id)), None)
            if change is None or change["undone"]:
                raise NotFound(f"no change to undo: {change_id}")
            now, target, old = int(self._clock()), change["target"], change["from"]
            # Going back is the owner's choice, so what comes back is never NAOTA's again.
            if change["kind"] == "group":
                self._store_mode(data, target, old, "owner")
            else:
                data["signatures"].pop(target, None)
                if old:
                    data["signatures"][target] = {"rule": old, "set_by": "owner",
                                                  "label": change["label"], "at": now}
            change.update(undone=True, undone_at=now)
            return self._told(change)

    def _told(self, change: dict | None) -> dict | None:
        """Saves what a change did and hands out a copy with its sentence."""
        if change is None:
            return None
        self._file.save()
        return {**change, "text": describe(change, self._say)}

    def _put_group(self, data, group, mode, by, reason) -> dict | None:
        old, old_by, _ = self._mode(data, group)
        if old == mode and not (old_by == "core" and by == "owner"):
            return None
        # The owner picking what NAOTA had set is a change too: the mode is theirs from now.
        self._store_mode(data, group, mode, by)
        return self._log(data, "group", group, old, mode, reason, by, "")

    def _store_mode(self, data: dict, group: str, mode: str, by: str) -> None:
        if mode == "off" and self._mode(data, group)[0] != "off":
            data["dropped"][group] = 0
        data["groups"][group] = {"mode": mode, "set_by": by, "since": int(self._clock())}
        # Whatever led here has been acted on: reactions start again from nothing.
        data["feedback"] = [f for f in data["feedback"] if f["group"] != group]

    def _put_rule(self, data, key, rule, label, by, reason) -> dict | None:
        rules = data["signatures"]
        entry = rules.get(key, {})
        old, old_by = entry.get("rule", ""), entry.get("set_by", "default")
        # The owner confirming NAOTA's mute is a real change: urgent ones go quiet too.
        if old == rule and not (rule == "mute" and by == "owner" and old_by != "owner"):
            return None
        label = str(label or entry.get("label") or key.partition("|")[2])[:LABEL_LENGTH]
        rules.pop(key, None)
        if rule:
            # No ceiling here: a special rule stays until somebody removes it.
            rules[key] = {"rule": rule, "set_by": by, "label": label, "at": int(self._clock())}
        return self._log(data, "kind", key, old, rule, reason, by, label)

    def _log(self, data, kind, target, old, new, reason, by, label) -> dict:
        change = {"id": secrets.token_hex(ID_BYTES), "ts": int(self._clock()), "kind": kind,
                  "target": target, "from": old, "to": new, "reason": reason, "set_by": by,
                  "label": label, "undone": False}
        data["changes"] = (data["changes"] + [change])[-MAX_CHANGES:]
        return change

    # Learning from reactions

    def react(self, message: Mapping, value: str = "", axis: str = "") -> dict:
        """A feeling (`value`) and/or a button (`axis`) on an inbox message.

        Returns {"changes", "messages"}.
        """
        given = {"value": value or "", "axis": axis or ""}
        if (not any(given.values()) or given["value"] != _part(given, "value", FEELINGS)
                or given["axis"] != _part(given, "axis", BUTTONS)):
            raise BadValue(f"unknown reaction: {value!r}, {axis!r}")
        value, axis = given["value"], given["axis"]
        group, sig = kind_of(message)
        key, filtered = f"{group}|{sig}", bool(message.get("filtered"))
        label, mid = str(message.get("title") or ""), str(message.get("id") or "")
        entry = {"ts": int(self._clock()), "group": group, "sig": sig, "filtered": filtered,
                 **given, "score": 0, "mid": mid}
        with self._file.lock:
            data = self._file.data(strict=True)
            # One vote per message: a new feeling or button replaces the earlier one.
            earlier = [f for f in data["feedback"] if mid and f.get("mid") == mid]
            for old in earlier:
                entry["value"] = entry["value"] or _part(old, "value", FEELINGS)
                entry["axis"] = entry["axis"] or _part(old, "axis", BUTTONS)
            entry["score"] = score_of(entry)
            data["feedback"] = ([f for f in data["feedback"] if f not in earlier]
                                + [entry])[-MAX_FEEDBACK:]
            changes = []
            muted = data["signatures"].get(key, {}).get("rule") == "mute"
            if axis == "not_needed":
                urgent = level_of(notice_from(message), group) == "urgent"
                changes.append(self._put_rule(data, key, "mute", label,
                                              "owner" if urgent else "core", axis))
            elif axis == "needed" and (filtered or muted):
                changes.append(self._put_rule(data, key, "always", label, "owner", axis))
            changes.append(self._shift_group(data, group))
            told = [self._told(change) for change in changes if change]
            if not told:
                self._file.save()
        return {"changes": told, "messages": [change["text"] for change in told]}

    def _shift_group(self, data: dict, group: str) -> dict | None:
        """Moves the group one step when recent reactions clearly lean one way."""
        mode, _, since = self._mode(data, group)
        now, step = self._clock(), MODES.index(mode)
        votes = [f for f in data["feedback"] if f["group"] == group and f["ts"] >= since
                 and 0 <= now - f["ts"] < FEEDBACK_WINDOW]
        scores = [score_of(f) for f in votes]
        filtered = [score_of(f) for f in votes if f.get("filtered")]
        if sum(scores) <= -SHIFT_SCORE and mode != "off":
            count = sum(score < 0 for score in scores)
            return self._put_group(data, group, MODES[step + 1], "core", f"disliked:{count}")
        if sum(filtered) >= SHIFT_SCORE and mode != "all":
            count = sum(score > 0 for score in filtered)
            return self._put_group(data, group, MODES[step - 1], "core", f"liked:{count}")
        return None

    # Views

    def find_groups(self, text: str) -> list[str]:
        """Groups by key, by shown name or by part of one, in any language the app speaks.
        The closest sort of match wins; several groups mean the words fit them all."""
        wanted = words_of(text)
        names = {group: [words_of(name) for name in (group, *pair, self._say(*pair))]
                 for group, pair in GROUP_NAMES.items()}
        for fits in (lambda name: wanted == name, lambda name: f" {wanted} " in f" {name} ",
                     lambda name: wanted in name):
            found = [group for group in GROUPS if wanted and any(map(fits, names[group]))]
            if found:
                return found
        return []

    def view(self) -> dict:
        """The answer of GET /notify/policy, newest changes and rules first."""
        with self._file.lock:
            data = self._file.data()
            groups = []
            for group in GROUPS:
                mode, by, since = self._mode(data, group)
                groups.append({"group": group, "name": group_name(group, self._say), "mode": mode,
                               "set_by": by, "since": since,
                               "dropped": data["dropped"].get(group, 0)})
            rules = [{"key": key, "group": key.partition("|")[0], "sig": key.partition("|")[2],
                      "rule": e["rule"], "set_by": e["set_by"], "label": e["label"], "at": e["at"]}
                     for key, e in sorted(reversed(data["signatures"].items()),
                                          key=lambda item: -item[1]["at"])]
            changes = [{**c, "text": describe(c, self._say)} for c in reversed(data["changes"])]
            return {"groups": groups, "rules": rules, "changes": changes,
                    "default": DEFAULT_MODE, "modes": list(MODES), "broken": self._file.broken}
