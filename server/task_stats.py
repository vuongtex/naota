"""Numbers behind the Tasks page: what the owner finished, what Naota finished, what to hand over.

Nothing here imports the app. Everything from outside arrives through Ports, so loading the
file has no side effects and it runs alone under test.
"""
import logging
import math
import os
import re
import time
from array import array
from collections import namedtuple
from dataclasses import dataclass
from datetime import date, datetime, time as clock_time, timedelta, tzinfo
from pathlib import Path
from typing import Any, Callable, Iterable

import work_log

log = logging.getLogger("naota.task_stats")

KINDS = ("kanban", "reminder", "notify", "loop", "watch")
STATUSES = ("ok", "retry", "ask", "fail")
DEFAULT_MINUTES = {"kanban": 20, "reminder": 10, "notify": 2, "loop": 5, "watch": 3}
MAX_MINUTES = 1440   # one run never saves more than a whole day
DEFAULT_DAYS = 7     # contract: the page opens on one week
MAX_DAYS = 401       # contract (T15): the date picker's long spans show every day today
HEAT_DAYS = 84       # contract lengths printed on the page
GOLD_DAYS = 28
HABIT_DAYS = 30
IDEA_DAYS = 30
WEEKS = 8
NIGHT_FROM, NIGHT_TO = 22, 7
MOVED_MIN = 2        # from the second move on it is more often an avoided task than not
DELAYED_TOP = 5      # contract (T16): the card prints five rows, five hand-over buttons
REPEAT_MIN = 2       # the second tick by hand is "doing it again"
IDEAS_MAX = 3        # contract (T17): three idea boxes on the card
IDEAS_MOVED = 2      # contract (T17): often-moved tasks come first and take at most two
UNKNOWN_HOUR = 14    # old ticks without a clock time: the slot nearest to when owners really tick
ONE = timedelta(days=1)
T_TASK, T_HABIT, T_APPT, T_NAOTA, T_ON_OK, T_ON_ALL = range(6)
DONE_COLS = (T_TASK, T_HABIT, T_APPT)

_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
_HM = re.compile(r"(\d{1,2}):(\d{2})")
_LOOP_FILE = re.compile(r"\d{4}-\d{2}-\d{2}\.md")
_LOOP_HEAD = re.compile(r"## \[(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\] (.+?) · loop\b")
_loop_cache: dict[str, tuple] = {}  # day file -> ((mtime, size), runs, finished count)

Pick = Callable[[str, str], str]  # (Vietnamese text, English text) -> the one for the current reader
TEXT = {  # every sentence a reader can get, as (Vietnamese, English); the caller's picker chooses
    "no_brain": ("Chưa biết xem số liệu của bộ não nào.", "Tell me which brain to show numbers for."),
    "bad_brain": ("Không tìm thấy bộ não này.", "That brain could not be found."),
    "bad_body": ("Chưa nhận được số phút nào để lưu.", "No minutes arrived to save."),
    "save_failed": ("Chưa lưu được số phút, bạn thử lại sau nhé.",
                    "The minutes could not be saved, please try again later."),
    "failed": ("Chưa tính được số liệu, bạn thử lại sau nhé.",
               "The numbers could not be worked out, please try again later."),
}


@dataclass
class Ports:
    """Everything the connector hands in. `brain` is always the brain's name."""
    brain_dir: Callable[[str], Any]              # -> the brain's folder; None or raises when unknown
    read_store: Callable[[str], dict]            # -> My Tasks store {tasks, projects, prefs, log}
    edit_store: Callable[[str, Callable[[dict], None]], Any]  # runs fn(store) under the store's own lock, then saves
    repeat_days: Callable[[dict, date, date], Iterable[date]]  # days a repeating task/habit/appointment falls on, both ends included
    streak: Callable[[dict, date], tuple]        # (task, day) -> (current streak, frozen)
    task_tags: Callable[[dict], Iterable[str]]   # tag (project) ids of a task
    board_events: Callable[[str, float, float], Iterable[dict]]  # {ts, status, id, title, seconds, agent, agent_name}, no Team jobs
    board_done_total: Callable[[str], int]       # finished board jobs over the brain's whole life
    reminders: Callable[[str], dict]             # reminders.json content
    agent_names: Callable[[str], dict]           # agent id -> name, for this brain only
    who_set: Callable[[str], dict]               # the chatbot unit's "who set it" answer (same as GET /tasks/bots)
    tz: Callable[[], tzinfo]                     # the owner's time zone
    now: Callable[[], float] = time.time


Event = namedtuple("Event", "ts kind status seconds job agent agent_name")


def _fail(key: str, pick: Pick | None) -> dict:
    """Which text the reader gets is the caller's call; with no picker it is the first, Vietnamese."""
    first, second = TEXT[key]
    return {"ok": False, "error": pick(first, second) if pick else first}


def _num(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) < 1e15


def _day(text) -> date | None:
    if isinstance(text, str) and _DAY.fullmatch(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            pass
    return None


def _hm(text) -> clock_time | None:
    found = _HM.fullmatch(text.strip()) if isinstance(text, str) else None
    if found and int(found[1]) < 24 and int(found[2]) < 60:
        return clock_time(int(found[1]), int(found[2]))
    return None


def _span(first: date, last: date) -> Iterable[date]:
    for i in range((last - first).days + 1):
        yield first + timedelta(days=i)


def _pct(part: int, whole: int) -> int | None:
    return round(100 * part / whole) if whole else None


def _safe(label: str, default, fn, *args):
    """One broken source counts as empty; the rest of the page still gets its numbers."""
    try:
        return fn(*args)
    except Exception:
        log.warning("task stats: %s failed, counted as empty", label, exc_info=True)
        return default


class _Clock:
    """The owner's wall clock: every day and hour on the page is theirs, not the server's."""

    def __init__(self, zone: tzinfo, now: float):
        self.zone, self.now = zone, now
        self.today = datetime.fromtimestamp(now, zone).date()

    def local(self, ts: float) -> tuple[date, int]:
        moment = datetime.fromtimestamp(ts, self.zone)
        return moment.date(), moment.hour

    def at(self, day: date, hm: clock_time = clock_time.min) -> float:
        return datetime.combine(day, hm, self.zone).timestamp()

    def hour(self, ts) -> int:
        try:
            return self.local(ts)[1] if _num(ts) else UNKNOWN_HOUR
        except (OverflowError, OSError, ValueError):
            return UNKNOWN_HOUR


def pick_range(frm, to, today: date) -> tuple[date, date]:
    """Both ends included. Anything missing or wrong means the last seven days."""
    first, last = _day(frm), _day(to)
    if first is None or last is None or first > last:
        first, last = today - timedelta(days=DEFAULT_DAYS - 1), today
    if (last - first).days + 1 > MAX_DAYS:  # keep the end: every "latest" chart hangs on it
        first = last - timedelta(days=MAX_DAYS - 1)
    return first, last


def clean_minutes(raw) -> dict:
    """Keep only whole, non-negative, believable minutes for the five kinds; drop the rest one by one."""
    out = {}
    for kind in KINDS if isinstance(raw, dict) else ():
        value = raw.get(kind)
        if isinstance(value, str) and value.strip().isdecimal() and len(value.strip()) <= len(str(MAX_MINUTES)):
            value = int(value)
        if isinstance(value, float) and math.isfinite(value):
            value = math.floor(value)  # T19: a typed fraction saves its whole part; floor keeps -0.5 negative
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_MINUTES:
            out[kind] = value
    return out


def minutes_of(store) -> dict:
    prefs = store.get("prefs") if isinstance(store, dict) else None
    return {**DEFAULT_MINUTES, **clean_minutes(prefs.get("minutes") if isinstance(prefs, dict) else None)}


# ---------------------------------------------------------------- owner side


class _Owner:
    """Per-day tallies of what the owner finished, plus the lists that describe today's state."""

    def __init__(self):
        self.days: dict[date, list] = {}    # day -> [task, habit, appt, naota ticks, on time, with a due day]
        self.hours: dict[date, list] = {}   # day -> 24 counts, appointments left out
        self.overdue = 0
        self.tags: dict[str, list] = {}     # tag id -> [done, total]
        self.moved: list[dict] = []
        self.habits: list[dict] = []
        self.repeats: list[tuple] = []      # (ticks by the owner's own hand, task)

    def add(self, day: date, col: int, hour: int | None = None, by: str = "me") -> list:
        row = self.days.setdefault(day, [0] * 6)
        row[col] += 1
        row[T_NAOTA] += by == "naota"
        if hour is not None:
            self.hours.setdefault(day, [0] * 24)[hour] += 1
        return row

    def total(self, first: date, last: date, cols=DONE_COLS) -> int:
        return sum(self.days[d][c] for d in _span(first, last) if d in self.days for c in cols)

    def by_hour(self, first: date, last: date) -> list:
        out = [0] * 24
        for d in _span(first, last):
            for hour, n in enumerate(self.hours.get(d, ())):
                out[hour] += n
        return out


def _appt_days(task: dict, ports: Ports, clock: _Clock, lo: date, hi: date) -> Iterable[date]:
    """Days on which an appointment was over. With no clock time there is no end to pass, so none."""
    start, end = _hm(task.get("time")), _hm(task.get("end"))
    end = end or start  # a start alone is also the end
    if end is None:
        return
    spill = ONE if start and end < start else timedelta(0)  # runs past midnight
    if task.get("repeat"):
        days = _safe("repeat days", [], lambda: list(ports.repeat_days(task, lo - ONE, hi)))
    else:
        days = [d for d in [_day(task.get("date"))] if d]
    for day in days:
        over = day + spill
        if lo <= over <= hi and clock.at(over, end) <= clock.now:
            yield over


def _scan_owner(store: dict, ports: Ports, clock: _Clock, lo: date, hi: date) -> _Owner:
    """One pass over the store, however large: tallies for [lo, hi] and today's open lists."""
    own = _Owner()
    lo_ts, hi_ts = clock.at(lo), clock.at(hi + ONE)
    idea_lo = clock.today - timedelta(days=IDEA_DAYS - 1)
    tags_of = ports.task_tags
    for task in store.get("tasks") or []:
        if not isinstance(task, dict):
            continue
        status, habit = task.get("status"), task.get("habit")
        if task.get("kind") == "appt":
            if status != "cancelled":
                for day in _appt_days(task, ports, clock, lo, hi):
                    own.add(day, T_APPT)
            continue
        if task.get("repeat") or habit:
            active = bool(habit) and not (isinstance(habit, dict) and habit.get("off"))
            ticks = task.get("done_dates")
            by_hand = 0
            for key, tick in (ticks.items() if isinstance(ticks, dict) else ()):
                day = _day(key)
                if day is None:
                    continue
                tick = tick if isinstance(tick, dict) else {}
                by = "naota" if tick.get("by") == "naota" else "me"  # old ticks name nobody: the owner made them
                by_hand += by == "me" and idea_lo <= day <= clock.today
                if lo <= day <= hi:
                    own.add(day, T_HABIT if active else T_TASK, clock.hour(tick.get("at")), by)
            if status == "cancelled":
                continue
            if active:
                own.habits.append(task)
            elif task.get("repeat") and by_hand >= REPEAT_MIN:
                own.repeats.append((by_hand, task))
            continue
        if status == "cancelled":
            continue
        if tags_of:
            try:
                for tag in tags_of(task) or ():
                    row = own.tags.setdefault(str(tag), [0, 0])
                    row[0] += status == "done"
                    row[1] += 1
            except Exception:
                log.warning("task stats: task tags failed, tags left out", exc_info=True)
                tags_of, own.tags = None, {}
        due = _day(task.get("date"))
        if status == "done":
            at = task.get("done_at")
            if _num(at) and lo_ts <= at < hi_ts:
                day, hour = clock.local(at)
                row = own.add(day, T_TASK, hour, "naota" if task.get("done_by") == "naota" else "me")
                if due:
                    row[T_ON_ALL] += 1
                    row[T_ON_OK] += day <= due
            continue
        own.overdue += bool(due and due < clock.today)
        moves = task.get("moves")
        if _num(moves) and moves >= MOVED_MIN:
            own.moved.append(task)
    return own


def _habit_rows(own: _Owner, ports: Ports, clock: _Clock, to: date) -> list:
    last = min(to, clock.today)  # days still ahead are not misses
    rows = []
    for task in own.habits:
        habit = task["habit"] if isinstance(task.get("habit"), dict) else {}
        ticks = task.get("done_dates") if isinstance(task.get("done_dates"), dict) else {}
        first = max(to - timedelta(days=HABIT_DAYS - 1), _day(habit.get("start")) or date.min)
        due = set()
        if first <= last:
            due = set(_safe("repeat days", [], lambda: list(ports.repeat_days(task, first, last))))
        if clock.today.isoformat() not in ticks:
            due.discard(clock.today)  # today is not over yet
        done = sum(1 for d in due if d.isoformat() in ticks)
        cur, frozen = _safe("streak", (0, False), lambda: tuple(ports.streak(task, last))[:2])
        rows.append({"id": task.get("id"), "title": task.get("title") or "", "rate": _pct(done, len(due)),
                     "done": done, "sched": len(due), "cur": cur, "frozen": frozen})
    return rows


def _delayed(own: _Owner) -> list:
    """Open one-off tasks moved again and again, the most moved first: the page prints this order."""
    ranked = sorted(own.moved, key=lambda t: (-t["moves"], str(t.get("title") or ""), str(t.get("id"))))
    return [{"id": t.get("id"), "title": t.get("title") or "", "moves": int(t["moves"])} for t in ranked[:DELAYED_TOP]]


def _ideas(own: _Owner, delayed: list, minutes: dict) -> list:
    out = [{"kind": "moved", "id": d["id"], "title": d["title"], "n": d["moves"], "minutes": minutes["kanban"]}
           for d in delayed[:IDEAS_MOVED]]
    ranked = sorted(own.repeats, key=lambda pair: (-pair[0], str(pair[1].get("title") or "")))
    for n, task in ranked[:IDEAS_MAX - len(out)]:  # every box left belongs to repeats
        weekly = round(n * 7 / IDEA_DAYS * minutes["reminder"])  # the card says "per week"
        out.append({"kind": "repeat", "id": task.get("id"), "title": task.get("title") or "", "n": n, "minutes": weekly})
    return out


def _me(own: _Owner, store: dict, ports: Ports, clock: _Clock, frm, to, prev_from, prev_to) -> dict:
    by_day = {}
    for d in _span(frm, to):  # every day is present so the page need not fill gaps
        row = own.days.get(d, (0, 0, 0))
        by_day[d.isoformat()] = {"task": row[T_TASK], "habit": row[T_HABIT], "appt": row[T_APPT]}
    projects = []
    for p in store.get("projects") or []:
        row = own.tags.get(str(p.get("id"))) if isinstance(p, dict) else None
        if row and row[1]:
            projects.append({"id": p.get("id"), "name": p.get("name") or "", "color": p.get("color") or "",
                             "done": row[0], "total": row[1]})
    return {
        "done": own.total(frm, to), "prev_done": own.total(prev_from, prev_to), "by_day": by_day,
        "on_time": _pct(own.total(frm, to, (T_ON_OK,)), own.total(frm, to, (T_ON_ALL,))),
        "prev_on_time": _pct(own.total(prev_from, prev_to, (T_ON_OK,)), own.total(prev_from, prev_to, (T_ON_ALL,))),
        "overdue": own.overdue, "habit_done": own.total(frm, to, (T_HABIT,)),
        "appts": own.total(frm, to, (T_APPT,)), "naota_ticks": own.total(frm, to, (T_NAOTA,)),
        "heat": [{"d": d.isoformat(), "n": own.total(d, d)} for d in _span(to - timedelta(days=HEAT_DAYS - 1), to)],
        "gold": own.by_hour(to - timedelta(days=GOLD_DAYS - 1), to), "hours": own.by_hour(frm, to),
        "habits": _habit_rows(own, ports, clock, to), "projects": projects, "delayed": _delayed(own),
    }


# ---------------------------------------------------------------- Naota side


def _board(ports: Ports, brain: str, a: float, b: float) -> list:
    out = []
    for e in ports.board_events(brain, a, b) or ():
        if isinstance(e, dict) and not e.get("team") and e.get("status") in STATUSES and _num(e.get("ts")):
            out.append(Event(e["ts"], "kanban", e["status"], e.get("seconds"), f"k:{e.get('id')}",
                             str(e.get("agent") or ""), str(e.get("agent_name") or "")))
    return out


def _parse_loop(text: str) -> list:
    """Runs of one day file: (owner's wall time, loop id, failed)."""
    runs, open_run = [], None
    for line in text.splitlines():
        head = _LOOP_HEAD.match(line)
        if head:
            open_run = [datetime.strptime(head[1], "%Y-%m-%d %H:%M"), head[2].strip(), False]
            runs.append(open_run)
        elif line.startswith("## "):
            open_run = None  # some other section, not a loop run
        elif open_run is not None and line.strip():
            open_run[2] = line.lstrip().startswith("Lỗi:")  # only the first body line decides
            open_run = None
    return [tuple(r) for r in runs]


def _loops(root, clock: _Clock, a: float, b: float, life: dict) -> list:
    out = []
    folder = Path(root) / "Naota" / "loop-log"
    if not folder.is_dir():
        return out
    first = (clock.local(a)[0] - ONE).isoformat()
    last = (clock.local(b)[0] + ONE).isoformat()
    with os.scandir(folder) as entries:
        for entry in entries:
            if not _LOOP_FILE.fullmatch(entry.name):
                continue
            stat = entry.stat()
            mark = (stat.st_mtime_ns, stat.st_size)
            hit = _loop_cache.get(entry.path)
            if not hit or hit[0] != mark:  # past days never change, so they are read once
                runs = _parse_loop(Path(entry.path).read_text("utf-8", errors="replace"))
                hit = _loop_cache[entry.path] = (mark, runs, sum(1 for r in runs if not r[2]))
            life["loop"] += hit[2]
            if first <= entry.name[:10] <= last:
                for moment, name, failed in hit[1]:
                    out.append(Event(moment.replace(tzinfo=clock.zone).timestamp(), "loop",
                                     "fail" if failed else "ok", None, f"l:{name}", "", ""))
    return out


def _ledger(root, a: float, b: float, frm: date, to: date, clock: _Clock, life: dict, seen: dict):
    """The ledger adds itself up: handing over a full one run by run would cost seconds and memory."""
    book = work_log.tally(root, a, b, frm, to, clock.zone)
    for kind, n in book.life.items():
        life[kind] += n
    seen.update(refs=book.refs, since=book.since, upto=book.upto)
    return book


def _old_reminders(ports: Ports, brain: str, a: float, b: float, life: dict, seen: dict) -> list:
    """Last run of reminders the ledger never saw. Matched by id: the two clocks may differ."""
    out = []
    for r in (ports.reminders(brain) or {}).get("reminders") or []:
        if not isinstance(r, dict):
            continue
        ref, at = str(r.get("id") or ""), r.get("fired_at")
        if not _num(at) or at <= 0 or ref in seen["refs"]:
            continue
        if seen["since"] and seen["since"] <= at <= seen["upto"]:
            continue  # it ran inside the trimmed stretch, already in the totals
        kind = "notify" if r.get("mode") == "notify" else "reminder"
        status = "fail" if r.get("error") else "ok"
        life[kind] += status == "ok"
        if a <= at < b:
            out.append(Event(at, kind, status, None, f"r:{ref}", "", ""))
    return out


def _who(ports: Ports, brain: str) -> dict:
    """Job key -> chatbot, from the single "who set it" answer. Any trouble means nobody set anything."""
    try:
        answer = ports.who_set(brain)
        if not isinstance(answer, dict) or not answer.get("ok"):
            raise ValueError("the answer is not ok")
        bots = {str(bot["id"]): bot for bot in answer["bots"] if isinstance(bot, dict) and bot.get("id")}
        return {str(key): bots[str(bot_id)] for key, bot_id in answer["jobs"].items() if str(bot_id) in bots}
    except Exception:
        log.warning("task stats: asking who set the jobs failed, all unclaimed work goes to core", exc_info=True)
        return {}


def _doer(ev: Event, jobs: dict, names: dict | None) -> tuple[str, str]:
    """Row a run belongs to. `names` is None when the agent list could not be read."""
    if ev.agent:
        return ev.agent, ev.agent_name or str((names or {}).get(ev.agent) or "")
    bot = jobs.get(ev.job) if ev.job else None
    if bot:
        agent = str(bot.get("agent") or "")
        if agent and names and agent in names:
            return agent, str(names.get(agent) or "")
        return f"bot:{bot['id']}", str(bot.get("name") or "")  # never a row for an agent the brain is not known to have
    return "core", ""


class _Ai:
    def __init__(self):
        self.ok_days: dict[date, dict] = {}   # day -> {kind: finished runs}
        self.rel = dict.fromkeys(STATUSES, 0)
        self.hours = [0] * 24
        self.rows: dict[str, dict] = {}
        self.timed = array("d")

    def row(self, ev: Event, jobs: dict, names: dict | None) -> dict:
        key, name = _doer(ev, jobs, names)
        row = self.rows.setdefault(key, {"key": key, "name": "", "n": 0, "ok": 0, "fail": 0, "minutes": 0})
        row["name"] = row["name"] or name
        return row

    def count(self, first: date, last: date) -> dict:
        out = dict.fromkeys(KINDS, 0)
        for d in _span(first, last):
            for kind, n in self.ok_days.get(d, {}).items():
                out[kind] += n
        return out


def _scan_ai(events: list, book, clock: _Clock, frm: date, to: date, minutes: dict, jobs: dict, names) -> _Ai:
    ai = _Ai()
    if book:
        ai.ok_days, ai.hours = book.ok_days, book.hours
        for job, kind, status, n in book.groups:
            ai.rel[status] += n
            if status != "retry":
                row = ai.row(Event(None, kind, status, None, job, "", ""), jobs, names)
                row[status] += n
                if status == "ok":
                    row["n"] += n
                    row["minutes"] += n * minutes[kind]
    for ev in events:
        day, hour = clock.local(ev.ts)
        if ev.status == "ok":
            per = ai.ok_days.setdefault(day, {})
            per[ev.kind] = per.get(ev.kind, 0) + 1
        if not frm <= day <= to:
            continue
        ai.rel[ev.status] += 1
        if ev.status == "retry":
            continue  # a retry is neither finished nor broken, and earns no row
        row = ai.row(ev, jobs, names)
        if ev.status == "ask":
            continue  # T18: waiting for the owner shows the row and adds to no column
        if ev.status == "fail":
            row["fail"] += 1
            continue
        row["n"] += 1
        row["ok"] += 1
        row["minutes"] += minutes[ev.kind]
        ai.hours[hour] += 1
        if _num(ev.seconds) and ev.seconds > 0:  # only finished runs that recorded a run time
            ai.timed.append(ev.seconds)
    ai.timed.extend(book.seconds if book else ())
    return ai


def _saved(counts: dict, minutes: dict) -> int:
    return sum(counts[kind] * minutes[kind] for kind in KINDS)


def _share(ai_done: int, me_done: int) -> int:
    return round(100 * ai_done / (ai_done + me_done)) if ai_done + me_done else 0


def _handoffs(store: dict, a: float, b: float) -> int:
    book = store.get("log")
    marks = book.get("handoffs") if isinstance(book, dict) else None
    return sum(1 for ts in (marks if isinstance(marks, list) else ()) if _num(ts) and a <= ts < b)


# ---------------------------------------------------------------- answers


def _root(ports: Ports, brain, pick: Pick | None):
    """(folder, None) for a known brain, else (None, error answer)."""
    if not isinstance(brain, str) or not brain.strip():
        return None, _fail("no_brain", pick)
    root = _safe("brain folder", None, ports.brain_dir, brain)
    return (root, None) if root else (None, _fail("bad_brain", pick))


def compute_stats(ports: Ports, brain, frm=None, to=None, pick: Pick | None = None) -> dict:
    """The whole GET /tasks/stats answer for one brain. Blocking: call it off the event loop."""
    try:
        root, error = _root(ports, brain, pick)
        return error or _stats(ports, brain, root, frm, to)
    except Exception:
        log.exception("task stats: could not build the numbers for %s", brain)
        return _fail("failed", pick)


def _stats(ports: Ports, brain: str, root, frm, to) -> dict:
    clock = _Clock(ports.tz(), ports.now())
    frm, to = pick_range(frm, to, clock.today)
    days = (to - frm).days + 1
    prev_from, prev_to = frm - timedelta(days=days), frm - ONE
    store = _safe("my tasks store", {}, ports.read_store, brain)
    store = store if isinstance(store, dict) else {}
    minutes = minutes_of(store)

    own_lo = min(prev_from, to - timedelta(days=HEAT_DAYS - 1))
    own = _safe("owner tasks", None, _scan_owner, store, ports, clock, own_lo, to) or _Owner()
    me = _me(own, store, ports, clock, frm, to, prev_from, prev_to)

    a = clock.at(min(prev_from, to - timedelta(days=WEEKS * 7 - 1)))
    b = min(clock.now + 1, clock.at(to + ONE))
    life = dict.fromkeys(KINDS, 0)
    seen = {"refs": set(), "since": 0.0, "upto": 0.0}
    events = _safe("board events", [], _board, ports, brain, a, b)
    life["kanban"] = _safe("board total", 0, lambda: int(ports.board_done_total(brain) or 0))
    events += _safe("loop log", [], _loops, root, clock, a, b, life)
    book = _safe("work log", None, _ledger, root, a, b, frm, to, clock, life, seen)
    events += _safe("reminder store", [], _old_reminders, ports, brain, a, b, life, seen)
    events = [ev for ev in events if a <= ev.ts < b]
    # One question per answer, and only when some run could belong to a chatbot.
    claimable = any(ev.job and not ev.agent for ev in events) or (book and any(job for job, *_ in book.groups))
    jobs = _who(ports, brain) if claimable else {}
    names = _safe("agent names", None, ports.agent_names, brain)
    scan = _scan_ai(events, book, clock, frm, to, minutes, jobs, names if isinstance(names, dict) else None)

    now_n, prev_n = scan.count(frm, to), scan.count(prev_from, prev_to)
    ai_done, ai_prev = sum(now_n.values()), sum(prev_n.values())
    ai = {
        "done": ai_done, "prev_done": ai_prev,
        "share": _share(ai_done, me["done"]), "prev_share": _share(ai_prev, me["prev_done"]),
        "saved": _saved(now_n, minutes), "prev_saved": _saved(prev_n, minutes), "saved_total": _saved(life, minutes),
        "by_kind": {kind: {"n": now_n[kind], "minutes": now_n[kind] * minutes[kind]} for kind in KINDS},
        "agents": sorted(scan.rows.values(), key=lambda r: (-r["n"], -r["minutes"], r["key"])),
        "hours": scan.hours, "night": sum(scan.hours[NIGHT_FROM:]) + sum(scan.hours[:NIGHT_TO]),
        "rel": scan.rel, "avg_seconds": int(round(sum(scan.timed) / len(scan.timed))) if scan.timed else 0,
        "handoffs": _handoffs(store, clock.at(frm), clock.at(to + ONE)),
        "prev_handoffs": _handoffs(store, clock.at(prev_from), clock.at(frm)),
    }
    weeks = []
    for back in range(WEEKS - 1, -1, -1):  # the last week ends on the last day of the period
        w_to = to - timedelta(days=7 * back)
        w_from = w_to - timedelta(days=6)
        counts = scan.count(w_from, w_to)
        weeks.append({"from": w_from.isoformat(), "to": w_to.isoformat(), "me": own.total(w_from, w_to),
                      "ai": sum(counts.values()), "saved": _saved(counts, minutes)})
    return {"ok": True, "range": {"from": frm.isoformat(), "to": to.isoformat(), "days": days},
            "prev": {"from": prev_from.isoformat(), "to": prev_to.isoformat()}, "minutes": minutes,
            "me": me, "ai": ai, "weeks": weeks, "ideas": _ideas(own, me["delayed"], minutes)}


def save_minutes(ports: Ports, body, pick: Pick | None = None) -> dict:
    """POST /tasks/stats/minutes: store the valid values, keep everything else in the store as it is."""
    if not isinstance(body, dict) or not isinstance(body.get("minutes"), dict):
        return _fail("bad_body", pick)
    brain = body.get("brain")
    root, error = _root(ports, brain, pick)
    if error:
        return error
    fresh = clean_minutes(body["minutes"])

    def apply(store: dict) -> None:
        prefs = store.get("prefs")
        if not isinstance(prefs, dict):
            prefs = store["prefs"] = {}
        kept = prefs.get("minutes")
        prefs["minutes"] = {**(kept if isinstance(kept, dict) else {}), **fresh}  # kinds not sent keep their value

    try:
        if fresh:
            ports.edit_store(brain, apply)
        return {"ok": True, "minutes": minutes_of(ports.read_store(brain))}
    except Exception:
        log.exception("task stats: could not save minutes for %s", brain)
        return _fail("save_failed", pick)


def make_router(ports: Ports, picker: Callable[[Any], Pick | None] | None = None):
    """The two addresses. Plain `def` handlers: FastAPI runs them in its thread pool, off the event loop.

    `picker(request)` is the connector's: it returns the pick(vi, en) for that request's reader.
    """
    from fastapi import APIRouter, Body, Request  # imported here so loading this file needs nothing installed

    router = APIRouter()

    @router.get("/tasks/stats")
    def stats(request: Request):
        q = request.query_params
        return compute_stats(ports, q.get("brain", ""), q.get("from"), q.get("to"), picker and picker(request))

    @router.post("/tasks/stats/minutes")
    def minutes(request: Request, body: Any = Body(None)):
        return save_minutes(ports, body, picker and picker(request))

    return router
