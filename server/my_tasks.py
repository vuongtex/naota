"""Tasks the owner keeps for themself: the "Mine" tab of the Tasks page (spec nhiem-vu-spec 8.2).

Storage: one JSON file per brain, <brain>/Naota/my-tasks.json, shaped
{"tasks": [...], "projects": [...], "rev": n}.

What the page shows as TAGS is stored under `projects`. Each task holds `tags`, a list of tag ids;
the legacy single-value `project` field mirrors the first tag so old readers keep working, and a
store written before tags existed is read as tags = [project]. `subs` holds the checklist
[{t, done}]. For a repeating task every new occurrence starts with an empty checklist; what was
ticked is parked on that day's `done_dates` entry so an untick can bring it back.

A repeating task stays a single record. Finished occurrences are keys of `done_dates`
("YYYY-MM-DD" -> {"at": epoch, "by": "me" | "naota"}). Missed occurrences, streaks and similar
figures are derived from the schedule plus `done_dates` on the page (dashboard/tasks.js) and are
never written down.

HTTP API. Request bodies are JSON and carry `brain` to pick the store, as in the other stores.
  GET /my-tasks (query brain): the whole store plus coach lines, clean days and done_total.
  POST /my-tasks: create a task from the body; answers {ok, task}.
  POST /my-tasks/update: edit task `id` with whichever fields the body holds.
  POST /my-tasks/check: mark task `id` done; `date` targets one occurrence of a repeat, `by` says
    who ticked it. /my-tasks/uncheck reverses that.
  POST /my-tasks/delete removes task `id`; /my-tasks/restore puts a deleted `task` back (undo).
  POST /my-tasks/move: move or `copy` task `id` from `from_brain` to `to_brain`.
  POST /my-tasks/project: create or edit a tag (id, name, color, pinned, order), or with
    `order_ids` reorder every tag. /my-tasks/project/delete drops tag `id`; its tasks remain.
  GET /my-tasks/calendar (query brain, days): read-only Google Calendar events via owner_calendar.py.
  POST /my-tasks/mark with kind "over_clear": count one clearing of all overdue tasks (a badge).

Daily pulse: `star` marks one of the day's priorities (the page allows three per day). A repeat may
carry `skip_dates` ({date: epoch}): occurrences skipped on purpose, handled but never "done". The
store also keeps `clean` = {days: {date: "c"|"i"|"x"|"e"}, over_clears: n}; see judge_clean_days.

Habit coach: once a day the background model ("Naota Core") writes the encouragement lines used by
the page and by reminders into <brain>/Naota/habit-coach.json, and keeps a log of which nudge style
was followed by the habit actually being done (coach_prompt). Without a model, or when its answer
is unusable, the built-in lines are used.
"""

from __future__ import annotations

import asyncio, calendar, contextlib, json, kept, re, time, uuid  # noqa: E401
from typing import Any, Callable, Optional
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Body, Query

import localefmt
import store_guard

STORE = 'my-tasks.json'
MAX_TASKS = 2000
MAX_DONE_DATES = 800  # finished occurrences kept per repeat, roughly two years of daily ticks
KINDS = ('task', 'appt')
UNITS = ('day', 'week', 'month', 'year')
REMINDS = ('auto', 'time', 'off')
MAX_TAGS = 20
MAX_SUBS = 100
MAX_SKIPS = 400
CLEAN_BACK = 60  # days the first clean-day pass looks back
CLEAN_KEEP = 400  # judged days retained in the store
# Every item in "Mine" gets reminded, not only habits.
APPT_REMIND_DEFAULT = 15  # matches the page's "15 minutes before" for an appointment left unset
AGENDA_AT = '07:30'  # the morning summary of today's items
AGENDA_UNTIL = '21:00'  # after this a late-started server skips that day's summary
AGENDA_MAX = 12  # items listed by name; any extra are only counted
LATE_GRACE_MIN = 60  # a timed reminder missed while the server was down still goes out this late

_ISO_DAY_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
_CLOCK_RE = re.compile(r'^\d{2}:\d{2}$')
_HEX_COLOR_RE = re.compile(r'^#[0-9a-fA-F]{6}$')
_CARD_ID_RE = re.compile(r'[\w.-]{1,80}')
_CARD_DAY_RE = re.compile(r'\d{4}-\d{2}-\d{2}')
_DEFAULT_BRAIN = 'brain'


@dataclass
class MyTasksDeps:
    brain_root: Callable[[str], str]
    atomic_write_text: Callable[[str, str], None]
    # For reminders: which brains the scheduler walks, how to message the owner, the local zone.
    scheduler_brains: Callable[[], list] | None = None
    notify: Callable[..., Any] | None = None
    tz: Callable[[], Any] | None = None
    # Habit coach: `await ask(prompt)` returns the background model's text, raises if none is set up.
    ask: Callable[[str], Any] | None = None
    # Google Calendar: `await calendar(brain, start_iso, end_iso)` -> {ok, connected, events, error}.
    calendar: Callable[..., Any] | None = None
    # Header countdown: maps a brain key to the dashboard's brain-picker value, so a click opens it.
    brain_ui: Callable[[str], str] | None = None


def _now() -> float:
    return time.time()


def _today_local() -> str:
    """Today on the owner's clock; the server itself often runs on UTC."""
    return localefmt.today_str()


def _failure(vi: str, en: str) -> dict:
    message = localefmt.chu(vi, en)
    return dict(ok=False, error=message)


def _not_found() -> dict:
    return _failure('không thấy việc này', 'task not found')


def _clean_date(v) -> Optional[str]:
    text = str(v or '').strip()
    return text if _ISO_DAY_RE.match(text) else None


def _clean_time(v) -> str:
    text = str(v or '').strip()
    if not _CLOCK_RE.match(text):
        return ''
    hours, minutes = int(text[:2]), int(text[3:])
    return text if hours < 24 and minutes < 60 else ''


def _is_clock(value) -> bool:
    return bool(_CLOCK_RE.match(str(value or '')))


def _clock_minutes(hm: str) -> int:
    hours, minutes = int(hm[:2]), int(hm[3:5])
    return hours * 60 + minutes


def _clock_text(total_minutes: int) -> str:
    return '%02d:%02d' % divmod(total_minutes, 60)


def _is_weekday_number(item) -> bool:
    return str(item).lstrip('-').isdigit() and 0 <= int(item) <= 6


def _int_or(value, fallback):
    """int(value), or `fallback` when the value is not a number (other errors still raise)."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def clean_repeat(r) -> Optional[dict]:
    """Normalise a repeat rule to {unit, n[, days]}; None when it is not a valid rule.
    `days` (weekly rules only) are weekday numbers with 0 = Sunday."""
    unit = str(r.get('unit') or '') if isinstance(r, dict) else None
    if unit in UNITS:
        rule = {'unit': unit, 'n': min(365, max(1, _int_or(r.get('n') or 1, 1)))}
        if unit == 'week':
            picked = {int(item) for item in (r.get('days') or []) if _is_weekday_number(item)}
            rule['days'] = sorted(picked)
        return rule
    return None


def _habit_settings(h: dict) -> dict:
    remind = h.get('remind')
    settings = {
        'start': _clean_date(h.get('start')) or _today_local(),
        'remind': remind if remind in REMINDS else 'auto',
        'at': _clean_time(h.get('at')) or '21:00',
    }
    if h.get('off'):
        settings['off'] = True
    return settings


def clean_habit(h) -> Optional[dict]:
    return _habit_settings(h) if isinstance(h, dict) else None


def clean_tags(v) -> list:
    """Tag ids as given, trimmed, without repeats, capped at MAX_TAGS."""
    if not isinstance(v, list):
        return []
    unique: list = []
    for raw in v:
        tag = str(raw or '').strip()[:40]
        if tag and tag not in unique:
            unique.append(tag)
    return unique[:MAX_TAGS]


def task_tags(task: dict) -> list:
    """Tags of a task; a pre-tags record with a single `project` reads as that one tag."""
    tags = task.get('tags')
    if isinstance(tags, list):
        return clean_tags(tags)
    legacy = task.get('project')
    return [legacy] if legacy else []


def _assign_tags(task: dict, tags: list) -> None:
    task.update(tags=tags, project=tags[0] if tags else '')


def _clean_subtasks(items: list) -> list:
    kept_items = []
    for item in items[:MAX_SUBS]:
        label = str(item.get('t') or '').strip() if isinstance(item, dict) else ''
        if label:
            kept_items.append({'t': label[:300], 'done': bool(item.get('done'))})
    return kept_items


_SKIP = object()  # a cleaner's way of saying "leave the stored value alone"


def _text_field(limit: int, strip: bool = False):
    def convert(value):
        text = str(value or '')
        if strip:
            text = text.strip()
        return text[:limit]

    return convert


def _known_kind(value):
    return value if value in KINDS else _SKIP


def _subtask_list(value):
    return _clean_subtasks(value) if isinstance(value, list) else _SKIP


# Every editable field with its cleaner, in the order they are written onto a task.
# `tags` and `project` both end up in _assign_tags; `project` only counts when `tags` is absent.
_FIELD_CLEANERS = (
    ('title', _text_field(300, strip=True)),
    ('notes', _text_field(5000)),
    ('kind', _known_kind),
    ('date', _clean_date),
    ('time', _clean_time),
    ('end', _clean_time),
    ('repeat', clean_repeat),
    ('tags', clean_tags),
    ('project', _text_field(40)),
    ('remind', _text_field(8)),
    ('location', _text_field(300)),
    ('subs', _subtask_list),
    ('habit', clean_habit),
    ('from_naota', bool),
    ('prep', _text_field(500)),
    ('star', bool),
)


def _apply(task: dict, p: dict) -> None:
    """Write the editable fields found in payload `p` onto `task`, cleaned; absent keys are untouched."""
    for name, clean in _FIELD_CLEANERS:
        value = clean(p.get(name)) if name in p else _SKIP
        if value is _SKIP:
            pass
        elif name == 'tags':
            _assign_tags(task, value)
        elif name != 'project':
            task[name] = value
        elif 'tags' not in p:
            # The legacy single-tag field only counts when the payload has no `tags`.
            _assign_tags(task, [value] if value else [])
    # Needs the stored skips too, so it cannot be a plain cleaner.
    if 'skip_dates' in p:
        task['skip_dates'] = clean_skips(p.get('skip_dates'), task.get('skip_dates'))


def _real_epoch(value) -> bool:
    return isinstance(value, (int, float)) and value > 1


def clean_skips(new, old=None) -> dict:
    """Occurrences skipped on purpose, {"YYYY-MM-DD": epoch of the skip}. A date that was already
    skipped keeps its original time (the clean-day judge depends on it), a new date takes the given
    epoch or now, and keys that are not dates are dropped."""
    previous = old if isinstance(old, dict) else {}
    pairs = new.items() if isinstance(new, dict) else []
    result = {}
    for raw_day, stamp in pairs:
        day = _clean_date(raw_day)
        if day and stamp:
            earlier = previous.get(day)
            if not _real_epoch(earlier):
                earlier = stamp if _real_epoch(stamp) else _now()
            result[day] = earlier
    newest = sorted(result.items())[-MAX_SKIPS:]
    return dict(newest)


# ---------------------------------------------------------------- clean days
# Backs the "Nhịp hôm nay" streak on the Tasks page. A day is clean ("c") when everything due by
# then was dealt with (done, moved, skipped or deleted), nothing overdue remained and at least one
# task was finished. The first unclean day freezes the chain ("i"), a second in a row breaks it
# ("x"); a day with nothing due and nothing finished is empty ("e") and leaves the chain alone.
# Past days are judged exactly once from the timestamps in the store and then stored, so editing
# a task later cannot rewrite history. Today is judged live by the page.
def _day_of_epoch(ts: float, tz) -> str:
    moment = datetime.fromtimestamp(float(ts), tz)
    return moment.date().isoformat()


def _is_active_habit_task(t: dict) -> bool:
    setup = t.get('habit') or {}
    return bool(setup) and not setup.get('off')


def _counts_as_task(t) -> bool:
    """True for plain tasks: not an appointment and not a live habit."""
    return isinstance(t, dict) and t.get('kind') != 'appt' and not _is_active_habit_task(t)


def _latest_occurrence(rule: dict, anchor: str, iso: str) -> Optional[str]:
    """Most recent day on or before `iso` (and not before `anchor`) the rule falls on."""
    start = date.fromisoformat(iso)
    for back in range(400):
        candidate = (start - timedelta(days=back)).isoformat()
        if candidate < anchor:
            break
        if occurs_on(rule, anchor, candidate):
            return candidate
    return None


def _midnight_after(day: str, tz) -> float:
    next_day = date.fromisoformat(day) + timedelta(days=1)
    return datetime.combine(next_day, datetime.min.time(), tz).timestamp()


def _repeat_verdict(t: dict, day: str, cutoff: float) -> tuple:
    """(finished on `day`, latest occurrence still open at `cutoff`) for a repeating task."""
    finished = t.get('done_dates') or {}
    skipped = t.get('skip_dates') or {}
    occurrence = _latest_occurrence(t['repeat'], t.get('date') or day, day)
    still_open = False
    if occurrence:
        tick = finished.get(occurrence)
        skip = skipped.get(occurrence)
        ticked_in_time = isinstance(tick, dict) and float(tick.get('at') or 0) < cutoff
        skipped_in_time = isinstance(skip, (int, float)) and skip < cutoff
        still_open = not (ticked_in_time or skipped_in_time)
    return day in finished, still_open


def _one_off_verdict(t: dict, day: str, cutoff: float, tz) -> tuple:
    """The same pair for a one-off task: ticked on `day`, and due by then but not done in time."""
    done_at = float(t.get('done_at') or 0)
    is_done = t.get('status') == 'done' and bool(done_at)
    finished = is_done and _day_of_epoch(done_at, tz) == day
    due = t.get('date')
    return finished, bool(due and due <= day and not (is_done and done_at < cutoff))


def judge_day(tasks: list, day: str, tz=None) -> str:
    """Verdict for one past day as the store saw it at that day's end: "c" clean, "u" unclean,
    "e" empty."""
    cutoff = _midnight_after(day, tz)
    open_count = 0
    finished_count = 0
    for task in tasks:
        existed = _counts_as_task(task) and not float(task.get('created_at') or 0) >= cutoff
        if existed and task.get('repeat'):
            finished, still_open = _repeat_verdict(task, day, cutoff)
        elif existed:
            finished, still_open = _one_off_verdict(task, day, cutoff, tz)
        else:
            finished = still_open = False
        finished_count += int(finished)
        open_count += int(still_open)
    if open_count:
        return 'u'
    return 'c' if finished_count else 'e'


def judge_clean_days(data: dict, today: str, tz=None, back: int = CLEAN_BACK) -> bool:
    """Fill data["clean"]["days"] for every day up to yesterday that has no verdict yet.
    Returns True when at least one day was added."""
    verdicts = data.setdefault('clean', {}).setdefault('days', {})
    tasks = data.get('tasks') or []
    if not tasks:
        return False
    created_days = [
        _day_of_epoch(t.get('created_at'), tz)
        for t in tasks
        if isinstance(t, dict) and t.get('created_at')
    ]
    oldest = min(created_days) if created_days else today
    begin = max(oldest, (date.fromisoformat(today) - timedelta(days=back)).isoformat())
    if verdicts:
        after_last = date.fromisoformat(max(verdicts)) + timedelta(days=1)
        begin = max(begin, after_last.isoformat())
    added = False
    cursor = date.fromisoformat(begin)
    while cursor.isoformat() < today:
        iso = cursor.isoformat()
        verdict = judge_day(tasks, iso, tz)
        if verdict == 'u':
            yesterday = verdicts.get((cursor - timedelta(days=1)).isoformat())
            verdict = 'x' if yesterday in ('i', 'x') else 'i'
        verdicts[iso] = verdict
        added = True
        cursor += timedelta(days=1)
    overflow = len(verdicts) - CLEAN_KEEP
    if overflow > 0:
        for old_day in sorted(verdicts)[:overflow]:
            verdicts.pop(old_day, None)
    return added


def done_total(tasks: list) -> int:
    """Lifetime count of finished tasks: one per ticked one-off task, one per finished occurrence of a
    repeat. Habits and appointments are not counted. The page celebrates 10, 25, 50, 100..."""
    total = 0
    for task in filter(_counts_as_task, tasks):
        if task.get('repeat'):
            total += len(task.get('done_dates') or {})
        elif task.get('status') == 'done':
            total += 1
    return total


# ---------------------------------------------------------------- habits
# Same calendar maths as the page (dashboard/tasks.js occursOn / habitCalc), for server-side nudges.
def _sunday_based_weekday(d: date) -> int:
    return (d.weekday() + 1) % 7


def _monday_week_index(d: date) -> int:
    return (d.toordinal() - d.weekday()) // 7


def _same_day_of_month(first: date, other: date) -> bool:
    """`other` matches `first`'s day of month, clamped to the last day in shorter months."""
    month_length = calendar.monthrange(other.year, other.month)[1]
    if first.day == other.day:
        return True
    return first.day > month_length and other.day == month_length


def _daily_hit(rule: dict, first: date, target: date, every: int) -> bool:
    return (target.toordinal() - first.toordinal()) % every == 0


def _weekly_hit(rule: dict, first: date, target: date, every: int) -> bool:
    weekdays = rule.get('days') or [_sunday_based_weekday(first)]
    if _sunday_based_weekday(target) not in weekdays:
        return False
    weeks_apart = _monday_week_index(target) - _monday_week_index(first)
    return weeks_apart % every == 0


def _monthly_hit(rule: dict, first: date, target: date, every: int) -> bool:
    months_apart = (target.year - first.year) * 12 + target.month - first.month
    return _same_day_of_month(first, target) and months_apart % every == 0


def _yearly_hit(rule: dict, first: date, target: date, every: int) -> bool:
    same_date = first.month == target.month and _same_day_of_month(first, target)
    return same_date and (target.year - first.year) % every == 0


_UNIT_MATCHERS = {
    'day': _daily_hit,
    'week': _weekly_hit,
    'month': _monthly_hit,
    'year': _yearly_hit,
}


def occurs_on(rep: Optional[dict], anchor: str, iso: str) -> bool:
    """Does the repeat rule started on `anchor` land on `iso`? Weeks start on Monday, as on the page."""
    if not (rep and anchor) or iso < anchor:
        return False
    every = max(1, int(rep.get('n') or 1))
    first, target = date.fromisoformat(anchor), date.fromisoformat(iso)
    unit = rep.get('unit')
    matcher = _UNIT_MATCHERS.get(unit) if isinstance(unit, str) else None
    return bool(matcher) and matcher(rep, first, target, every)


def habit_state(task: dict, today: str) -> dict:
    """Streak figures for one habit, by the page's rules: only scheduled days count, one miss
    freezes the streak and a second miss in a row resets it."""
    rule = task.get('repeat')
    setup = task.get('habit') or {}
    anchor = task.get('date') or setup.get('start') or today
    first_day = max(anchor, setup.get('start') or anchor)
    ticks = task.get('done_dates') or {}
    streak = 0
    misses = 0
    last_scheduled = None
    marks: dict = {}
    cursor = date.fromisoformat(first_day)
    final = date.fromisoformat(today)
    while cursor <= final:
        iso = cursor.isoformat()
        if not occurs_on(rule, anchor, iso):
            marks[iso] = 'r'
        elif iso in ticks:
            streak += 1
            misses = 0
            marks[iso] = 'f'
        elif iso == today:
            marks[iso] = 'todo'
            break
        else:
            misses += 1
            if misses == 1:
                marks[iso] = 'i'
            else:
                marks[iso] = 'x'
                if last_scheduled and marks.get(last_scheduled) == 'i':
                    marks[last_scheduled] = 'x'
                streak = 0
        if marks[iso] != 'r':
            last_scheduled = iso
        cursor += timedelta(days=1)
    today_mark = marks.get(today)
    resting = today_mark == 'r'
    previous = last_scheduled if last_scheduled and last_scheduled != today else None
    frozen = bool(previous and marks.get(previous) == 'i' and (today_mark == 'todo' or resting))
    return {
        'cur': streak,
        'rest': resting,
        'done_today': today_mark == 'f',
        'frozen': frozen,
        'days': marks,
    }


def usual_time(task: dict, tz=None) -> str:
    """Median clock time of the latest 30 ticks; "" when there are fewer than 3."""
    recent = sorted((task.get('done_dates') or {}).items())[-30:]
    minutes = []
    for _day, entry in recent:
        stamp = float(entry.get('at') or 0) if isinstance(entry, dict) else 0
        if stamp > 0:
            moment = datetime.fromtimestamp(stamp, tz)
            minutes.append(moment.hour * 60 + moment.minute)
    if len(minutes) < 3:
        return ''
    minutes.sort()
    return _clock_text(minutes[len(minutes) // 2])


def nudge_time(task: dict, state: dict, tz=None) -> str:
    """Clock time of today's habit reminder: the fixed time when one is set, otherwise half an
    hour after the usual time (half an hour before it while frozen, leaving time to recover)."""
    setup = task.get('habit') or {}
    if setup.get('remind') == 'time':
        return setup.get('at') or '21:00'
    base = usual_time(task, tz) or task.get('time') or setup.get('at') or '21:00'
    at = _clock_minutes(base)
    shifted = max(360, at - 30) if state.get('frozen') else min(1380, at + 30)
    return _clock_text(shifted)


def is_habit(t: dict) -> bool:
    return _is_active_habit_task(t)


def open_on(t: dict, day: str) -> bool:
    """The item falls on `day` and has not been done or skipped for that day."""
    rule = t.get('repeat')
    if not rule:
        return t.get('date') == day and t.get('status') != 'done'
    if not occurs_on(rule, t.get('date') or day, day):
        return False
    handled = (t.get('done_dates') or {}, t.get('skip_dates') or {})
    return all(day not in record for record in handled)


def remind_minutes(t: dict) -> Optional[int]:
    """Lead time in minutes for a timed item's reminder, None for no reminder. "0" means off (the
    page's choice). Unset: appointments use the page default, tasks are reminded at their time."""
    choice = str(t.get('remind') or '').strip()
    if choice in ('0', 'off'):
        return None
    if choice.isdigit():
        return int(choice)
    if t.get('kind') == 'appt':
        return APPT_REMIND_DEFAULT
    return 0


def timed_due(t: dict, day: str, hm: str) -> bool:
    """Should this timed item be reminded now? The window runs from the lead time before its start
    until a little after (covering a server that was down), once per day via `reminded`.
    Habits are left to their own nudge."""
    plain_item = isinstance(t, dict) and not is_habit(t)
    if not (plain_item and _is_clock(t.get('time')) and t.get('reminded') != day):
        return False
    lead = remind_minutes(t)
    if lead is None or not open_on(t, day):
        return False
    starts = _clock_minutes(t['time'])
    return starts - lead <= _clock_minutes(hm) < starts + LATE_GRACE_MIN


def countdown(tasks: list, day: str, hm: str) -> list:
    """Today's appointments that are inside their reminder window right now (from the lead time,
    15 when unset, up to the start). The header counts these down for the owner. Earliest first."""
    now_minutes = _clock_minutes(hm)
    upcoming = [item for item in tasks or [] if _counting_down(item, day, now_minutes)]
    return sorted(upcoming, key=lambda item: item['time'])


def _counting_down(item, day: str, now_minutes: int) -> bool:
    """An open appointment on `day` whose window (lead time, at least one minute) holds now."""
    is_appt = isinstance(item, dict) and item.get('kind') == 'appt'
    if not (is_appt and _is_clock(item.get('time'))):
        return False
    lead = remind_minutes(item)
    if lead is None or not open_on(item, day):
        return False
    starts = _clock_minutes(item['time'])
    return starts - max(lead, 1) <= now_minutes < starts


def timed_text(t: dict, hm: str) -> str:
    if t.get('kind') != 'appt':
        title = t.get('title') or ''
        at = t.get('time') or ''
        if _clock_minutes(at) <= _clock_minutes(hm):
            return localefmt.chu(f'Đến giờ: {title} ({at}).', f'Time for: {title} ({at}).')
        return localefmt.chu(f'Sắp tới giờ: {title} lúc {at}.', f'Coming up: {title} at {at}.')
    return appt_text(t)


def _agenda_order(t: dict) -> tuple:
    if _is_clock(t.get('time')):
        return (0, t['time'])
    return (1, str(t.get('title') or ''))


def _is_overdue_one_off(t: dict, day: str) -> bool:
    if t.get('repeat') or t.get('kind') == 'appt' or t.get('status') == 'done':
        return False
    due = t.get('date')
    return bool(due) and due < day


def agenda(tasks: list, day: str) -> tuple:
    """(today's open items with timed ones first in time order, number of overdue one-off tasks).
    Habits are skipped because they get their own daily nudge."""
    todays: list = []
    overdue = 0
    for item in (x for x in tasks if isinstance(x, dict) and not is_habit(x)):
        if open_on(item, day):
            todays.append(item)
        elif _is_overdue_one_off(item, day):
            overdue += 1
    todays.sort(key=_agenda_order)
    return todays, overdue


def _agenda_bullet(t: dict) -> str:
    label = str(t.get('title') or '').strip()
    at = t.get('time') if _is_clock(t.get('time')) else ''
    return '- ' + (f'{at} {label}' if at else label)


def agenda_text(items: list, over: int) -> str:
    """Morning summary: today's items, then the overdue count. Empty string when there is neither."""
    if not (items or over):
        return ''
    count = len(items)
    # Each entry is (Vietnamese line, English line); bullets read the same in both.
    if items:
        rows = [(f'Hôm nay bạn có {count} việc:', f'Today you have {count} item(s):')]
    else:
        rows = [('Hôm nay chưa có việc nào trong Việc của tôi.', 'Nothing is on today in Mine.')]
    rows += [(bullet, bullet) for bullet in map(_agenda_bullet, items[:AGENDA_MAX])]
    hidden = count - AGENDA_MAX
    if hidden > 0:
        rows.append((f'... và {hidden} việc nữa.', f'... and {hidden} more.'))
    if over:
        rows.append((f'Còn {over} việc quá hạn chưa xong.', f'{over} overdue task(s) still open.'))
    vi_lines, en_lines = zip(*rows)
    return localefmt.chu('\n'.join(vi_lines), '\n'.join(en_lines))


def appt_text(task: dict) -> str:
    title = task.get('title')
    at = task.get('time')
    place = task.get('location') or ''
    vi_place = f' tại {place}' if place else ''
    en_place = f', {place}' if place else ''
    return localefmt.chu(
        f'Sắp tới giờ hẹn: {title} lúc {at}{vi_place}.',
        f'Coming up: {title} at {at}{en_place}.',
    )


def nudge_text(task: dict, state: dict) -> str:
    title = task.get('title') or ''
    streak = state.get('cur')
    if state.get('frozen'):
        streak = state['cur']
        return localefmt.chu(
            f'Nhắc giữ lửa: {title}. Lần trước bạn đã bỏ, làm hôm nay là gỡ băng, '
            f'bỏ nữa là mất chuỗi {streak} ngày.',
            f'Habit reminder: {title}. You skipped last time; do it today to thaw it, '
            f'skip again and the {streak}-day streak is gone.',
        )
    if streak:
        return localefmt.chu(
            f'Nhắc giữ lửa: {title}. Chuỗi đang {streak} ngày, làm nốt hôm nay nhé.',
            f"Habit reminder: {title}. The streak is at {streak} days, do today's one.",
        )
    return localefmt.chu(
        f'Nhắc thói quen: {title}. Làm hôm nay để bắt đầu chuỗi giữ lửa.',
        f'Habit reminder: {title}. Do it today to start the streak.',
    )


# A reminder from "Mine" ends with the same row the Tasks page shows (tick box, name, open
# button), so the owner can tick or open the item straight from the message. It is one markdown
# link, [name](#mt=<h|t|a>:<id>@<day>@<brain>), which chat-render.js turns into that row in the web
# chat and the bell. Telegram and Zalo only get the plain text, since an in-app link is useless
# there. Letters: h habit, t task, a appointment (appointments have no tick box).
_CARD_LETTER = {'habit': 'h', 'appt': 'a'}


def chat_card(task: dict, day: str, brain_ui: str = 'brain', kind: str = 'task') -> str:
    task_id = str(task.get('id') or '')
    if not _CARD_ID_RE.fullmatch(task_id) or not _CARD_DAY_RE.fullmatch(str(day or '')):
        return ''
    letter = _CARD_LETTER.get(kind, 't')
    # The title becomes the link text, so square brackets and line breaks must not survive.
    bare = re.sub(r'[\[\]]', '', str(task.get('title') or ''))
    label = re.sub(r'\s+', ' ', bare).strip()[:120] or task_id
    brain_part = quote(str(brain_ui or 'brain'), safe='')
    return f'[{label}](#mt={letter}:{task_id}@{day}@{brain_part})'


# ---- habit coach ----
COACH = 'habit-coach.json'
STYLES = ('cheer', 'sulk', 'challenge', 'why')
HEAD_KEYS = ('all', 'part', 'mile', 'rest', 'week', 'start')
COACH_LOG_MAX = 300
_COACH_LINE_LIMIT = 160
# Placeholders each coach line may contain; the page and the nudge substitute today's numbers.
_ALLOWED_PLACEHOLDERS = {
    'all': {'n'},
    'part': {'done', 'due', 'left'},
    'mile': {'left', 'name', 'n'},
    'rest': {'names'},
    'week': {'n'},
    'start': set(),
    'frozen': {'name', 'n'},
    'nudge': {'name', 'n'},
}
_PLACEHOLDER_RE = re.compile(r'\{(\w+)\}')


def _coach_line(v, key: str) -> str:
    """Sanitise one model-written line: one short line, no long dashes, and only placeholders that
    `key` is allowed to use. Anything else becomes ""."""
    line = re.sub(r'\s+', ' ', str(v or '')).strip().strip('"')
    line = re.sub(r'\s*\u2014\s*', ', ', line).replace('\u2013', '-')
    if not line or len(line) > _COACH_LINE_LIMIT:
        return ''
    used = set(_PLACEHOLDER_RE.findall(line))
    return line if used <= _ALLOWED_PLACEHOLDERS.get(key, set()) else ''


def style_stats(log: list) -> dict:
    """For each nudge style: how many were sent and how many were followed by the habit being done."""
    tally = {style: {'sent': 0, 'done': 0} for style in STYLES}
    for entry in log or []:
        bucket = tally.get(entry.get('style'))
        if bucket is not None and entry.get('sent'):
            bucket['sent'] += 1
            bucket['done'] += 1 if entry.get('done') else 0
    return tally


def _flag(value) -> str:
    return str(value).lower()


_STYLE_GUIDE = (
    'Styles: cheer (warm encouragement), sulk (playful sulking that you are left waiting), '
    'challenge (dare them to keep the\n'
    'streak), why (remind what the habit gives them). For each habit\'s "nudge", pick the '
    'style with the best done rate; while a\n'
    'style has fewer than 5 sends, try it now and then so you learn. Be specific to the habit, '
    'never generic.'
)
_LINE_RULES = (
    'Rules: each line at most 120 characters, one sentence or two, plain text, no emoji, never '
    'the long dash. Use ONLY these\n'
    "placeholders, the page fills them with today's numbers: all {n} (habits done); "
    'part {done} {due} {left};\n'
    'mile {left} (days to the next milestone) {name} {n} (the milestone); rest {names}; '
    'week {n} (percent this week);\n'
    'start (none); frozen {name} {n} (streak at stake); nudge {name} {n} (streak).'
)
_ANSWER_SHAPE = (
    'Answer with JSON only, no prose:\n'
    '{"head": {"all": "...", "part": "...", "mile": "...", "rest": "...", "week": "...", '
    '"start": "..."},\n'
    ' "habits": {"<id>": {"frozen": "...", "nudge": "...", "style": "cheer|sulk|challenge|why"}}}'
)


def _habit_prompt_row(h: dict) -> str:
    cells = [
        f'- id={h["id"]}',
        h['title'],
        f'streak {h["cur"]}',
        f'frozen={_flag(h["frozen"])}',
        f'done_today={_flag(h["done_today"])}',
        f'rest_today={_flag(h["rest"])}',
        f'usual_time={h["usual"] or "-"}',
        f'last14={h["last14"]}',
    ]
    return ' | '.join(cells)


def coach_prompt(habits: list, stats: dict, vi: bool) -> str:
    """Prompt for the background model. `habits` rows: {id, title, cur, frozen, done_today, rest,
    usual, last14}; last14 runs oldest first with f done, i frozen, x missed, r rest day, t today."""
    language = (
        'Vietnamese, addressing the user as "bạn" and yourself as "mình"' if vi else 'English'
    )
    habit_block = '\n'.join(_habit_prompt_row(h) for h in habits)
    style_block = '\n'.join(
        f'- {style}: sent {figures["sent"]}, done after {figures["done"]}'
        for style, figures in stats.items()
    )
    paragraphs = [
        "You are Naota, the user's assistant, coaching their daily habits. "
        f"Write today's short lines in {language}.",
        'Habits today:\n' + habit_block,
        'How each nudge style worked so far (a nudge "worked" when the habit was done later that '
        'day):\n' + style_block,
        _STYLE_GUIDE,
        _LINE_RULES,
        _ANSWER_SHAPE,
    ]
    return '\n\n'.join(paragraphs)


def _non_empty(mapping: dict) -> dict:
    return {key: value for key, value in mapping.items() if value}


def _json_object(text) -> Optional[dict]:
    """The outermost {...} in the model's text decoded as a dict, or None."""
    found = re.search(r'\{[\s\S]*\}', str(text or ''))
    decoded = None
    if found is not None:
        with contextlib.suppress(Exception):
            decoded = json.loads(found.group(0))
    return decoded if isinstance(decoded, dict) else None


def _habit_lines(raw: dict) -> dict:
    lines = _non_empty({key: _coach_line(raw.get(key), key) for key in ('frozen', 'nudge')})
    if lines.get('nudge'):
        style = raw.get('style')
        lines['style'] = style if style in STYLES else 'cheer'
    return lines


def parse_coach(text: str, ids: set) -> Optional[dict]:
    answer = _json_object(text)
    if answer is None:
        return None
    head_source = answer.get('head') or {}
    head = _non_empty({key: _coach_line(head_source.get(key), key) for key in HEAD_KEYS})
    per_habit = {}
    for habit_id, raw in (answer.get('habits') or {}).items():
        lines = _habit_lines(raw) if habit_id in ids and isinstance(raw, dict) else None
        if lines:
            per_habit[habit_id] = lines
    if not head and not per_habit:
        return None
    return {'head': head, 'habits': per_habit}


def fill(line: str, **v) -> str:
    def substitute(match):
        return str(v.get(match.group(1), match.group(0)))

    return _PLACEHOLDER_RE.sub(substitute, line)


_LAST14_LETTER = {'f': 'f', 'i': 'i', 'x': 'x', 'r': 'r', 'todo': 't'}


def _two_week_strip(task: dict, today: str) -> str:
    marks = habit_state(task, today).get('days') or {}
    oldest = date.fromisoformat(today) - timedelta(days=13)
    letters = []
    for offset in range(14):
        iso = (oldest + timedelta(days=offset)).isoformat()
        letters.append(_LAST14_LETTER.get(marks.get(iso), '-'))
    return ''.join(letters)


def _coach_row(t: dict, today: str, tz) -> dict:
    state = habit_state(t, today)
    return {
        'id': t['id'],
        'title': t.get('title') or '',
        'cur': state['cur'],
        'frozen': state['frozen'],
        'done_today': state['done_today'],
        'rest': state['rest'],
        'usual': usual_time(t, tz),
        'last14': _two_week_strip(t, today),
    }


def _empty_store() -> dict:
    return {'tasks': [], 'projects': [], 'rev': 0}


_STORE_NAME = ('việc của tôi', 'own tasks')


def _is_task_store(data) -> bool:
    return isinstance(data, dict) and all(
        isinstance(data.get(key, []), list) for key in ('tasks', 'projects')
    )


def _new_task_id() -> str:
    return 'm_' + uuid.uuid4().hex[:10]


def _blank_task(title: str, stamp: float) -> dict:
    return {
        'id': _new_task_id(),
        'kind': 'task',
        'title': title,
        'notes': '',
        'date': None,
        'time': '',
        'end': '',
        'repeat': None,
        'project': '',
        'tags': [],
        'status': 'open',
        'done_at': 0,
        'done_dates': {},
        'subs': [],
        'remind': '',
        'location': '',
        'habit': None,
        'created_at': stamp,
        'updated_at': stamp,
    }


def _deep_copy(task: dict) -> dict:
    return json.loads(json.dumps(task))


def _fresh_copy(task: dict) -> dict:
    """A deep copy filed under a new id, created and updated now."""
    twin = _deep_copy(task)
    twin['id'] = _new_task_id()
    twin['created_at'] = twin['updated_at'] = _now()
    return twin


def _within_cap(tasks: list) -> list:
    """At most MAX_TASKS tasks, giving up the oldest finished ones. Open tasks, repeating ones and
    appointments still to come are never dropped, so a list full of them may stay longer."""
    excess = len(tasks) - MAX_TASKS
    if excess <= 0:
        return tasks
    kept_tasks = []
    for task in tasks:
        if excess > 0 and task.get('status') == 'done' and not task.get('repeat'):
            excess -= 1
        else:
            kept_tasks.append(task)
    return kept_tasks


def _without_id(tasks: list, tid: str) -> list:
    return [t for t in tasks if t.get('id') != tid]


def _brain_of(p: dict) -> str:
    return str(p.get('brain') or _DEFAULT_BRAIN)


def _id_of(p: dict) -> str:
    return str(p.get('id') or '')


class MyTasks:
    """The owner's own tasks and habits; `_io` keeps file reads and writes one at a time."""

    def __init__(self, deps: MyTasksDeps):
        self.deps = deps
        self._io = asyncio.Lock()
        self._coach_tried: dict = {}  # brain root -> day the coach was last asked (one try per day)
        self._calendar_cache: dict = {}  # (brain, start, end) -> (epoch, answer)
        self.router = self._build_router()

    def _zone(self):
        return self.deps.tz() if self.deps.tz else None

    def _brain_ui_value(self, brain: str, fallback: str) -> str:
        if self.deps.brain_ui:
            with contextlib.suppress(Exception):
                return self.deps.brain_ui(brain)
        return fallback

    def _kept_root(self, brain: str):
        """The brain's resolved folder, or _SKIP when it cannot be resolved."""
        with contextlib.suppress(Exception):
            # Served from memory, safe on the event loop (see kept.py).
            return kept.resolved(self.deps.brain_root(brain))
        return _SKIP

    def _brains_with_store(self):
        """Brains the scheduler visits plus the default one, each real folder once, and only those
        that already have a store file."""
        listed = []
        if self.deps.scheduler_brains:
            with contextlib.suppress(Exception):
                listed = list(self.deps.scheduler_brains() or [])
        visited = set()
        for brain in listed + [_DEFAULT_BRAIN]:
            root = self._kept_root(brain)
            unseen = root is not _SKIP and root not in visited
            if unseen and self._store_path(brain).exists():
                visited.add(root)
                yield brain, root

    # ---- habit coach (habit-coach.json) ----
    def _coach_file(self, brain: str) -> Path:
        return Path(self.deps.brain_root(brain)) / 'Naota' / COACH

    def load_coach(self, brain: str) -> dict:
        empty = dict(date='', head={}, habits={}, log=[])
        try:
            stored = store_guard.read_json(self._coach_file(brain))
        except store_guard.StoreLocked:
            return store_guard.Held(empty)
        if stored is None:
            return empty
        stored.setdefault('log', [])
        return stored

    def save_coach(self, brain: str, d: dict) -> None:
        d['log'] = (d.get('log') or [])[-COACH_LOG_MAX:]
        target = self._coach_file(brain)
        store_guard.refuse_held(target, d)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.deps.atomic_write_text(str(target), json.dumps(d, ensure_ascii=False, indent=1))

    async def refresh_coach(self, brain: str, today: str) -> bool:
        """Have the background model write today's lines. True when new lines were stored."""
        if not self.deps.ask:
            return False
        data, past_coach = await self._locked(lambda: (self.load(brain), self.load_coach(brain)))
        zone = self._zone()
        rows = [
            _coach_row(t, today, zone)
            for t in data.get('tasks', [])
            if t.get('repeat') and _is_active_habit_task(t)
        ]
        if not rows:
            return False
        wants_vietnamese = localefmt.chu('vi', 'en') == 'vi'
        prompt = coach_prompt(rows, style_stats(past_coach.get('log')), wants_vietnamese)
        try:
            reply = await self.deps.ask(prompt)
        except Exception as exc:
            print(
                f'[my-tasks] habit coach: no model answer '
                f'({type(exc).__name__}: {str(exc)[:120]})'
            )
            return False
        parsed = parse_coach(reply, {row['id'] for row in rows})
        if not parsed:
            print('[my-tasks] habit coach: the answer was not usable, keeping the fixed lines')
            return False
        await self._locked(self._store_coach_lines, brain, today, parsed)
        return True

    def _store_coach_lines(self, brain: str, today: str, parsed: dict) -> None:
        latest = self.load_coach(brain)
        latest.update(date=today, head=parsed['head'], habits=parsed['habits'], at=_now())
        self.save_coach(brain, latest)

    async def _refresh_coach_quietly(self, brain: str, today: str) -> None:
        try:
            await self.refresh_coach(brain, today)
        except Exception as exc:
            print(f'[my-tasks] habit coach failed: {type(exc).__name__}: {exc}')

    def _credit_nudge(self, brain: str, task_id: str, day: str) -> None:
        """The habit was ticked on a day it got a nudge, so that nudge's style worked.
        Caller holds self._io."""
        journal = self.load_coach(brain)
        pending = (
            entry
            for entry in reversed(journal.get('log') or [])
            if entry.get('id') == task_id and entry.get('d') == day and not entry.get('done')
        )
        newest = next(pending, None)
        if newest is not None:
            newest['done'] = _now()
            self.save_coach(brain, journal)

    def _append_nudge(self, brain: str, entry: dict) -> None:
        journal = self.load_coach(brain)
        journal.setdefault('log', []).append(entry)
        self.save_coach(brain, journal)

    async def _log_nudge(self, brain: str, today: str, task_id, style: str) -> None:
        await self._locked(
            lambda: self._append_nudge(
                brain, {'d': today, 'id': task_id, 'style': style, 'sent': _now(), 'done': 0}
            )
        )

    # ---- task store (my-tasks.json) ----
    def _store_path(self, brain: str) -> Path:
        return Path(self.deps.brain_root(brain)) / 'Naota' / STORE

    @staticmethod
    def _normalised(stored: dict) -> dict:
        for key, default in (('tasks', []), ('projects', []), ('rev', 0)):
            stored.setdefault(key, default)
        # Older stores have a single `project` per task; give every task a real tags list.
        for t in stored['tasks']:
            needs_tags = isinstance(t, dict) and not isinstance(t.get('tags'), list)
            if needs_tags:
                t['tags'] = task_tags(t)
        return stored

    def load(self, brain: str) -> dict:
        try:
            stored = store_guard.read_json(self._store_path(brain), _is_task_store, _STORE_NAME)
        except store_guard.StoreLocked:
            return store_guard.Held(_empty_store())  # `save` refuses it
        return _empty_store() if stored is None else self._normalised(stored)

    def save(self, brain: str, data: dict) -> None:
        store_guard.refuse_held(self._store_path(brain), data)
        data['rev'] = int(data.get('rev') or 0) + 1
        data['tasks'] = _within_cap(data.get('tasks', []))
        path = self._store_path(brain)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.deps.atomic_write_text(str(path), json.dumps(data, ensure_ascii=False, indent=1))

    @staticmethod
    def _find(data: dict, tid: str) -> Optional[dict]:
        matches = (t for t in data.get('tasks', []) if t.get('id') == tid)
        return next(matches, None)

    def _saved_with_task(self, brain: str, store: dict, task: dict) -> dict:
        self.save(brain, store)
        return {'ok': True, 'task': task, 'rev': store['rev']}

    def _load_task(self, brain: str, tid: str) -> tuple:
        """(store, the task with id `tid` or None)."""
        store = self.load(brain)
        # Better than "task not found" about a task the owner is looking at.
        store_guard.refuse_held(self._store_path(brain), store)
        return store, self._find(store, tid)

    # ---- operations: synchronous, the caller holds self._io ----
    def create(self, brain: str, p: dict) -> dict:
        # Same cleaning as an edit; _apply below writes the title again from the payload.
        title = _FIELD_CLEANERS[0][1](p.get('title'))
        if not title:
            return _failure('thiếu tên việc', 'the task needs a title')
        task = _blank_task(title, _now())
        _apply(task, p)
        # A habit without its own schedule repeats every day.
        if not task.get('repeat') and task.get('habit'):
            task['repeat'] = {'unit': 'day', 'n': 1}
        store = self.load(brain)
        store['tasks'].append(task)
        return self._saved_with_task(brain, store, task)

    def update(self, brain: str, p: dict) -> dict:
        store, task = self._load_task(brain, _id_of(p))
        if task is None:
            return _not_found()
        before = task.get('date')
        _apply(task, p)
        after = task.get('date')
        # Pushing an unfinished one-off task to a later day counts as a move (for "tasks you keep moving").
        pushed_later = bool(before and after and after > before)
        if pushed_later and not task.get('repeat') and task.get('status') != 'done':
            task['moves'] = int(task.get('moves') or 0) + 1
        if not task.get('title'):
            return _failure('thiếu tên việc', 'the task needs a title')
        task['updated_at'] = _now()
        return self._saved_with_task(brain, store, task)

    def _tick_occurrence(self, brain: str, task: dict, task_id: str, day: str, by: str) -> None:
        ticks = task.setdefault('done_dates', {})
        ticks[day] = {'at': _now(), 'by': by}
        # A new occurrence starts with a clean checklist; the ticked items stay on this day's entry.
        checklist = task.get('subs') or []
        if any(item.get('done') for item in checklist):
            ticks[day]['subs'] = [dict(item) for item in checklist]
            task['subs'] = [{'t': item.get('t') or '', 'done': False} for item in checklist]
        if task.get('habit'):
            try:
                self._credit_nudge(brain, task_id, day)
            except Exception as exc:
                print(f'[my-tasks] habit coach log: {type(exc).__name__}: {exc}')
        excess = len(ticks) - MAX_DONE_DATES
        if excess > 0:
            for old_day in sorted(ticks)[:excess]:
                ticks.pop(old_day, None)

    @staticmethod
    def _untick_occurrence(task: dict, day: str) -> None:
        removed = task.setdefault('done_dates', {}).pop(day, None)
        if not isinstance(removed, dict) or not isinstance(removed.get('subs'), list):
            return
        # Bring the parked checklist back unless the owner has already started ticking it again.
        if not any(item.get('done') for item in task.get('subs') or []):
            task['subs'] = removed['subs']

    def check(
        self, brain: str, tid: str, date: str = '', by: str = 'me', done: bool = True
    ) -> dict:
        store, task = self._load_task(brain, tid)
        if task is None:
            return _not_found()
        actor = 'naota' if by == 'naota' else 'me'
        if task.get('repeat'):
            day = _clean_date(date) or datetime.now(self._zone()).date().isoformat()
            if done:
                self._tick_occurrence(brain, task, tid, day, actor)
            else:
                self._untick_occurrence(task, day)
        elif done:
            task['status'] = 'done'
            task['done_at'] = _now()
            task['done_by'] = actor
        else:
            task['status'] = 'open'
            task['done_at'] = 0
        task['updated_at'] = _now()
        return self._saved_with_task(brain, store, task)

    def delete(self, brain: str, tid: str, handoff: bool = False) -> dict:
        store, task = self._load_task(brain, tid)
        if task is None:
            return _not_found()
        store['tasks'] = _without_id(store['tasks'], tid)
        if handoff:
            # "Give to Naota": the stats page counts how often the owner hands a task over.
            history = store.setdefault('log', {})
            handed = list(history.get('handoffs') or [])
            handed.append(_now())
            history['handoffs'] = handed[-2000:]
        return self._saved_with_task(brain, store, task)

    def restore(self, brain: str, task: dict) -> dict:
        valid = isinstance(task, dict) and str(task.get('id') or '').startswith('m_')
        if not valid:
            return _failure('dữ liệu việc không hợp lệ', 'invalid task data')
        store, existing = self._load_task(brain, task['id'])
        if existing is None:
            store['tasks'].append(task)
            self.save(brain, store)
        return {'ok': True, 'rev': store['rev']}

    def _resolved_root(self, brain: str) -> Path:
        return Path(self.deps.brain_root(brain)).resolve()

    def move(self, from_brain: str, to_brain: str, tid: str, copy: bool = False) -> dict:
        same_folder = None
        if not to_brain:  # an empty name would resolve to the default brain
            return _failure('brain không hợp lệ', 'invalid brain')
        with contextlib.suppress(Exception):
            same_folder = self._resolved_root(from_brain) == self._resolved_root(to_brain)
        if same_folder is None:
            return _failure('brain không hợp lệ', 'invalid brain')
        if same_folder:
            return _failure(
                'brain nguồn và đích trùng nhau', 'source and target brain are the same'
            )
        source, original = self._load_task(from_brain, tid)
        if original is None:
            return _not_found()
        moved = _fresh_copy(original) if copy else _deep_copy(original)
        _assign_tags(moved, [])  # tag ids only mean something inside their own brain
        target = self.load(to_brain)
        target['tasks'].append(moved)
        # Write the target first: a crash in between leaves a duplicate rather than losing the task.
        self.save(to_brain, target)
        if not copy:
            source['tasks'] = [t for t in source['tasks'] if t.get('id') != tid]
            self.save(from_brain, source)
        return {'ok': True, 'task': moved}

    def _reorder_tags(self, brain: str, store: dict, wanted: list) -> dict:
        # Drag and drop or "move up/down": listed tags in that order, unlisted ones after them.
        order_ids = [str(item) for item in wanted]
        position = {tag_id: index for index, tag_id in enumerate(order_ids)}
        fallback = len(order_ids)

        def rank(tag: dict) -> tuple:
            return position.get(tag.get('id'), fallback), int(tag.get('order') or 0)

        store['projects'].sort(key=rank)
        for index, tag in enumerate(store['projects']):
            tag['order'] = index
        self.save(brain, store)
        return {'ok': True, 'projects': store['projects'], 'rev': store['rev']}

    def project(self, brain: str, p: dict) -> dict:
        store = self.load(brain)
        if isinstance(p.get('order_ids'), list):
            return self._reorder_tags(brain, store, p['order_ids'])
        tag_id = _id_of(p)
        tag = None
        if tag_id:
            tag = next((item for item in store['projects'] if item.get('id') == tag_id), None)
        new_name = str(p.get('name') or '').strip()
        if tag is None:
            if not new_name:
                return _failure('thiếu tên tag', 'the tag needs a name')
            tag = {
                'id': 'p_' + uuid.uuid4().hex[:8],
                'name': new_name[:80],
                'color': '#3b82f6',
                'pinned': False,
                'order': len(store['projects']),
            }
            store['projects'].append(tag)
        if new_name:
            tag['name'] = new_name[:80]
        color = str(p.get('color') or '')
        if _HEX_COLOR_RE.match(color):
            tag['color'] = color.lower()
        if 'pinned' in p:
            tag['pinned'] = bool(p.get('pinned'))
        # A non-numeric order leaves the stored position as it was.
        position = _int_or(p.get('order'), None) if 'order' in p else None
        if position is not None:
            tag['order'] = position
        self.save(brain, store)
        return {'ok': True, 'project': tag, 'rev': store['rev']}

    def project_delete(self, brain: str, pid: str) -> dict:
        store = self.load(brain)
        removed = next((item for item in store['projects'] if item.get('id') == pid), None)
        if removed is None:
            return _failure('không thấy tag này', 'tag not found')
        store['projects'] = [item for item in store['projects'] if item.get('id') != pid]
        affected = []
        for t in store['tasks']:
            tags = task_tags(t)
            if pid in tags:
                affected.append(t['id'])
                _assign_tags(t, [tag for tag in tags if tag != pid])
        self.save(brain, store)
        return {'ok': True, 'project': removed, 'tasks': affected, 'rev': store['rev']}

    async def upcoming(self, now: Optional[datetime] = None) -> list:
        """`countdown` across every brain the scheduler visits; each item also carries its brain
        and the epoch at which it starts."""
        moment = now or datetime.now(self._zone())
        today = moment.date().isoformat()
        hm = moment.strftime('%H:%M')
        found = []
        for brain, _root in self._brains_with_store():
            snapshot = await self._locked(lambda: list(self.load(brain).get('tasks', [])))
            for appt in countdown(snapshot, today, hm):
                hours, minutes = (int(part) for part in appt['time'].split(':'))
                starts = moment.replace(hour=hours, minute=minutes, second=0, microsecond=0)
                found.append(
                    {
                        'id': appt.get('id'),
                        'title': str(appt.get('title') or '')[:160],
                        'time': appt['time'],
                        'start_ts': starts.timestamp(),
                        'brain': brain,
                        'brain_ui': self._brain_ui_value(brain, brain),
                    }
                )
        found.sort(key=lambda item: item['start_ts'])
        return found

    # ---- reminders ----
    def _maybe_start_coach(self, brain: str, root, today: str, hm: str) -> None:
        if not self.deps.ask or hm < '05:00' or self._coach_tried.get(root) == today:
            return
        self._coach_tried[root] = today
        if self.load_coach(brain).get('date') != today:
            asyncio.create_task(self._refresh_coach_quietly(brain, today))

    @staticmethod
    def _wants_habit_nudge(t: dict, today: str) -> bool:
        setup = t.get('habit') or {}
        if not t.get('repeat') or not setup or setup.get('off'):
            return False
        return setup.get('remind') != 'off' and setup.get('nudged') != today

    def _habit_due(self, t: dict, today: str, hm: str, zone):
        """(t, habit state) once the habit is marked as nudged today, None when it is not due."""
        if t.get('kind') == 'appt' or not self._wants_habit_nudge(t, today):
            return None
        state = habit_state(t, today)
        if state['rest'] or state['done_today'] or hm < nudge_time(t, state, zone):
            return None
        t['habit']['nudged'] = today
        return t, state

    def _collect_due(self, store: dict, today: str, hm: str, zone) -> list:
        """Mark and return (task, habit state or None) for every reminder due now."""
        reminders = []
        for t in (item for item in store.get('tasks', []) if isinstance(item, dict)):
            if not timed_due(t, today, hm):
                hit = self._habit_due(t, today, hm, zone)
            else:
                # Timed task or appointment, from its lead time (15 for an unset appointment).
                t['reminded'] = today
                hit = (t, None)
            if hit is not None:
                reminders.append(hit)
        return reminders

    async def _send_reminder(self, brain: str, today: str, hm: str, t: dict, state, coach) -> None:
        if state is None:
            kind = 'appt' if t.get('kind') == 'appt' else 'task'
            message = timed_text(t, hm)
        else:
            kind = 'habit'
            coached = {}
            if coach.get('date') == today:
                coached = (coach.get('habits') or {}).get(t.get('id')) or {}
            if coached.get('nudge'):
                message = fill(coached['nudge'], name=t.get('title') or '', n=state['cur'])
            else:
                message = nudge_text(t, state)
            await self._log_nudge(brain, today, t.get('id'), coached.get('style') or 'fixed')
        card = chat_card(t, today, self._brain_ui_value(brain, 'brain') or 'brain', kind)
        body = message + '\n\n' + card if card else message
        dedup_key = f'{kind}:{t.get("id")}:{today}'
        extra = {'source': 'mytask'} if state is None else {}
        await self.deps.notify('', body, brain=brain, dedup=dedup_key, ngan=message, **extra)

    async def tick(self) -> int:
        """Deliver whatever in "Mine" is due: the morning list (once a day from AGENDA_AT), timed
        tasks and appointments around their time (`timed_due`), and habit nudges (once a day per
        habit, on a scheduled day not yet done, at the set time or after the usual time).
        Returns how many messages went out."""
        if not self.deps.notify:
            return 0
        zone = self._zone()
        moment = datetime.now(zone)
        today = moment.date().isoformat()
        hm = moment.strftime('%H:%M')
        delivered = 0
        for brain, root in self._brains_with_store():
            self._maybe_start_coach(brain, root, today, hm)
            morning_list, due = await self._locked(self._take_due, brain, today, hm, zone)
            if morning_list:
                delivered += await self._delivered(
                    'morning list',
                    lambda: self.deps.notify(
                        '', morning_list, brain=brain, dedup=f'agenda:{today}', source='mytask'
                    ),
                )
            has_habit = any(state is not None for _t, state in due)
            coach = self.load_coach(brain) if has_habit else {}
            for t, state in due:
                delivered += await self._delivered(
                    'habit reminder', lambda: self._send_reminder(brain, today, hm, t, state, coach)
                )
        return delivered

    def _take_due(self, brain: str, today: str, hm: str, zone) -> tuple:
        """(morning list text or '', due reminders) for one brain, marked as sent in its store.

        Everything in "Mine" reaches the bell (plus Telegram and push), once a day as the morning
        list. A brain whose separate morning brief already lists the owner's tasks can switch only
        this list off (agenda_enabled: false); timed and habit reminders are unaffected.
        """
        store = self.load(brain)
        if isinstance(store, store_guard.Held):
            return '', []  # nothing could be marked as sent; the next tick looks again
        morning_list = ''
        send_list = (
            store.get('agenda_enabled') is not False
            and AGENDA_AT <= hm < AGENDA_UNTIL
            and store.get('agenda_sent') != today
        )
        if send_list:
            store['agenda_sent'] = today
            morning_list = agenda_text(*agenda(store.get('tasks', []), today))
        due = self._collect_due(store, today, hm, zone)
        if due or send_list:
            self.save(brain, store)
        return morning_list, due

    @staticmethod
    async def _delivered(what: str, send) -> int:
        """1 once `await send()` finished, 0 after logging why it failed."""
        try:
            await send()
        except Exception as exc:
            print(f'[my-tasks] {what} not sent: {type(exc).__name__}: {exc}')
            return 0
        return 1

    # ---- HTTP ----
    def _list_payload(self, d: dict, c: dict, today: str) -> dict:
        frozen_lines = {
            habit_id: {'frozen': lines.get('frozen', '')}
            for habit_id, lines in (c.get('habits') or {}).items()
            if lines.get('frozen')
        }
        coach = {'date': c.get('date') or '', 'head': c.get('head') or {}, 'habits': frozen_lines}
        clean_block = d.get('clean') or {}
        window_start = (date.fromisoformat(today) - timedelta(days=CLEAN_BACK)).isoformat()
        recent_days = {
            day: verdict
            for day, verdict in (clean_block.get('days') or {}).items()
            if day >= window_start
        }
        clean = {'days': recent_days, 'over_clears': int(clean_block.get('over_clears') or 0)}
        return {
            'ok': True,
            'tasks': d['tasks'],
            'projects': d['projects'],
            'rev': d['rev'],
            'coach': coach,
            'clean': clean,
            'done_total': done_total(d['tasks']),
        }

    async def _calendar_events(self, brain: str, days: int) -> dict:
        if not self.deps.calendar:
            return {'ok': True, 'connected': False, 'events': []}
        midnight = datetime.now(self._zone()).replace(hour=0, minute=0, second=0, microsecond=0)
        if midnight.tzinfo is None:
            midnight = midnight.astimezone()
        span = max(1, min(int(days or 14), 62))
        start = midnight.isoformat()
        end = (midnight + timedelta(days=span)).isoformat()
        cache_key = (brain, start, end)
        cached = self._calendar_cache.get(cache_key)
        if cached and _now() - cached[0] < 300:
            return cached[1]
        try:
            answer = await self.deps.calendar(brain, start, end)
        except Exception as exc:
            answer = {
                'ok': False,
                'connected': True,
                'events': [],
                'error': f'{type(exc).__name__}: {str(exc)[:200]}',
            }
        if len(self._calendar_cache) > 50:
            self._calendar_cache.clear()
        self._calendar_cache[cache_key] = (_now(), answer)
        return answer

    async def _locked(self, action, *args):
        async with self._io:
            return action(*args)

    def _list_view(self, brain: str, today: str, zone) -> dict:
        store = self.load(brain)
        coach_lines = self.load_coach(brain)
        # Days since the previous visit are judged here, once, and stored.
        if not isinstance(store, store_guard.Held) and judge_clean_days(store, today, zone):
            self.save(brain, store)
        return self._list_payload(store, coach_lines, today)

    def _count_over_clear(self, brain: str) -> int:
        store = self.load(brain)
        counters = store.setdefault('clean', {})
        counters['over_clears'] = int(counters.get('over_clears') or 0) + 1
        self.save(brain, store)
        return counters['over_clears']

    def _body_routes(self) -> tuple:
        """POST routes that take a JSON body: (path, endpoint name, method, body -> arguments).
        The arguments are read before the store lock is taken; the method runs under it."""

        def day_of(body: dict) -> str:
            return str(body.get('date') or '')

        return (
            ('/my-tasks', 'my_tasks_create', self.create, lambda b: (_brain_of(b), b)),
            ('/my-tasks/update', 'my_tasks_update', self.update, lambda b: (_brain_of(b), b)),
            (
                '/my-tasks/check',
                'my_tasks_check',
                self.check,
                lambda b: (_brain_of(b), _id_of(b), day_of(b), str(b.get('by') or 'me'), True),
            ),
            (
                '/my-tasks/uncheck',
                'my_tasks_uncheck',
                self.check,
                lambda b: (_brain_of(b), _id_of(b), day_of(b), 'me', False),
            ),
            (
                '/my-tasks/delete',
                'my_tasks_delete',
                self.delete,
                lambda b: (_brain_of(b), _id_of(b), bool(b.get('handoff'))),
            ),
            (
                '/my-tasks/restore',
                'my_tasks_restore',
                self.restore,
                lambda b: (_brain_of(b), b.get('task')),
            ),
            (
                '/my-tasks/move',
                'my_tasks_move',
                self.move,
                lambda b: (
                    str(b.get('from_brain') or _DEFAULT_BRAIN),
                    str(b.get('to_brain') or ''),
                    _id_of(b),
                    bool(b.get('copy')),
                ),
            ),
            ('/my-tasks/project', 'my_tasks_project', self.project, lambda b: (_brain_of(b), b)),
            (
                '/my-tasks/project/delete',
                'my_tasks_project_delete',
                self.project_delete,
                lambda b: (_brain_of(b), _id_of(b)),
            ),
        )

    def _body_endpoint(self, name: str, method, arguments):
        async def endpoint(payload: dict = Body(None)):
            try:
                return await self._locked(method, *arguments(payload or {}))
            except store_guard.StoreLocked as exc:
                return {'ok': False, 'error': str(exc)}

        endpoint.__name__ = endpoint.__qualname__ = name
        return endpoint

    def _build_router(self) -> APIRouter:
        router = APIRouter()

        @router.get('/my-tasks')
        async def my_tasks_list(brain: str = Query('brain')):
            zone = self._zone()
            today = datetime.now(zone).date().isoformat()
            return await self._locked(self._list_view, brain, today, zone)

        @router.get('/my-tasks/next')
        async def my_tasks_next():
            """Appointments about to start in any brain the reminders visit (`countdown`). The
            header polls this every minute; it only reads the stores."""
            return {'ok': True, 'items': await self.upcoming()}

        @router.post('/my-tasks/mark')
        async def my_tasks_mark(payload: dict = Body(None)):
            """Record a moment the page celebrates. Only {kind: "over_clear"} exists so far: the
            owner just cleared every overdue task, and the badge counts how often."""
            body = payload or {}
            if body.get('kind') != 'over_clear':
                return _failure('không rõ sự kiện', 'unknown event')
            try:
                total = await self._locked(self._count_over_clear, _brain_of(body))
            except store_guard.StoreLocked as exc:
                return {'ok': False, 'error': str(exc)}
            return {'ok': True, 'over_clears': total}

        @router.get('/my-tasks/calendar')
        async def my_tasks_calendar(brain: str = Query('brain'), days: int = Query(14)):
            """Events from a connected calendar MCP, read only, from today 00:00 for `days` days.
            Answers are cached for five minutes."""
            return await self._calendar_events(brain, days)

        # The rest keep their registration order, which the route table snapshot checks.
        for path, name, method, arguments in self._body_routes():
            endpoint = self._body_endpoint(name, method, arguments)
            router.add_api_route(path, endpoint, methods=['POST'], name=name)

        return router


# The live instance, used in-process by the bundled naota-mine plugin (same idea as tasks.current()).
_FEATURE: Optional['MyTasks'] = None


def current() -> Optional['MyTasks']:
    return _FEATURE


def register(app, deps: MyTasksDeps) -> MyTasks:
    global _FEATURE
    feature = MyTasks(deps)
    app.include_router(feature.router)
    _FEATURE = feature
    return feature
