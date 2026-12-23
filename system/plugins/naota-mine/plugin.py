"""Bundled plugin: tool `naota_mytask`, the owner's personal list (tasks, appointments, habits) in chat.

The Tasks page has a "Mine" tab backed by server/my_tasks.py (spec: docs/dev/2026-10-nhiem-vu-spec.md, sections
7, 8.4 and 11). This plugin is the same list seen from a conversation, on whichever engine is running, and the
promise is symmetrical: anything the owner can do on that tab can be asked for in words. The store is used in
process, the way naota-task does it, so no extra HTTP route exists for this.

What the model can ask for:

    add       new one-off task, repeating task, habit, or appointment (kind=appt: date, time, end or duration,
              place, how many minutes ahead to remind)
    list      today by default; scope=upcoming for the next days, scope=all for every open item; name filters
    update    change any field of a single item (title, date, time, end, task <-> appt, repeat rule, place,
              reminder, notes, tags, habit on/off, star, done/open)
    delete    remove a single item; for a repeat that means the whole series
    skip      leave out one occurrence of a repeat (handled, but never counted as done)
    check / uncheck   tick or untick a one-off, or a given day of a repeat or habit

The risky part is ticking. A streak the owner did not earn, or one that breaks for no reason, costs their trust in
the whole page. So nothing that targets one item runs unless the name or id points at exactly one item; several
candidates are handed back for the model to ask about, and each tick made here carries by="naota", which the page
shows and the owner can reverse.

Replies go to the model, never straight to a screen, and are written in Vietnamese like the other tool results.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

import my_tasks

# Every spelling the owner might use for a weekday, by Sunday-first index (0 = Sunday).
_DAY_ALIASES = (
    ("cn", "chu nhat", "sun"),
    ("t2", "thu 2", "thu hai", "mon"),
    ("t3", "thu 3", "thu ba", "tue"),
    ("t4", "thu 4", "thu tu", "wed"),
    ("t5", "thu 5", "thu nam", "thu"),
    ("t6", "thu 6", "thu sau", "fri"),
    ("t7", "thu 7", "thu bay", "sat"),
)
_DAY_INDEX = {alias: index for index, names in enumerate(_DAY_ALIASES) for alias in names}
_DAY_LABEL = ("CN",) + tuple(f"T{n}" for n in range(2, 8))

# Words that, given for a date or a time, mean "clear it".
_CLEARING = {"", "none", "khong", "null", "bo", "xoa"}
_NEW_TAG_COLOR = "#3b82f6"

_UNIT_WORD = {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}
_DAY_END = 24 * 60 - 1
_DAILY = {"unit": "day", "n": 1}

_NO_BRAIN = "ERROR: chưa xác định brain hiện tại."
_STORE_DOWN = "ERROR: kho việc của tôi chưa sẵn sàng (máy chủ đang khởi động?). Thử lại sau vài giây."
_UNDATED = "chưa hẹn ngày"


# ---- small text and clock helpers ----


def _fold(value) -> str:
    """Comparable form of a name: lower case, no accents (đ counts as d), single spaces."""
    text = unicodedata.normalize("NFD", str(value or "").lower().replace("đ", "d"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return " ".join(text.split())


def _given(args: dict, key: str) -> bool:
    return args.get(key) is not None


def _to_minutes(clock: str) -> int:
    hours, minutes = int(clock[0:2]), int(clock[3:5])
    return hours * 60 + minutes


def _to_clock(total: int) -> str:
    hours, minutes = divmod(max(0, min(total, _DAY_END)), 60)
    return f"{hours:02d}:{minutes:02d}"


def _later(clock: str, minutes: int) -> str:
    """The clock `minutes` after `clock` (never less than five), capped at 23:59."""
    return _to_clock(_to_minutes(clock) + max(5, minutes))


def _parse_day(raw):
    """YYYY-MM-DD, or None for a clearing word. Anything else is a ValueError with the reason."""
    text = str(raw or "").strip()
    if _fold(text) in _CLEARING:
        return None
    if not my_tasks._clean_date(text):
        raise ValueError(f"ngày '{text}' không đúng dạng YYYY-MM-DD")
    return text


def _parse_clock(raw) -> str:
    """HH:MM (a missing leading zero is added), or "" for a clearing word."""
    text = str(raw or "").strip()
    if _fold(text) in _CLEARING:
        return ""
    if len(text) == 4 and text[1] == ":":
        text = f"0{text}"
    if not my_tasks._clean_time(text):
        raise ValueError(f"giờ '{text}' không đúng dạng HH:MM")
    return text


# ---- repeat rules ----


def _weekdays(raw) -> list:
    chosen = {_DAY_INDEX[key] for key in map(_fold, re.split(r"[,;/]+", str(raw or ""))) if key in _DAY_INDEX}
    return sorted(chosen)


def _parse_repeat(args: dict):
    """The repeat rule asked for by repeat/every/days, or None when repeat is not a known unit."""
    unit = _fold(args.get("repeat"))
    if unit not in _UNIT_WORD:
        return None
    try:
        every = int(args.get("every") or 1)
    except (TypeError, ValueError):
        every = 1
    rule = {"unit": unit, "n": max(1, every)}
    if unit == "week":
        rule["days"] = _weekdays(args.get("days"))
    return rule


def _say_repeat(rule) -> str:
    if not rule:
        return "không lặp"
    unit = rule.get("unit")
    count = rule.get("n") or 1
    word = _UNIT_WORD.get(unit, unit)
    said = f"mỗi {word}" if count == 1 else f"mỗi {count} {word}"
    weekdays = rule.get("days") if unit == "week" else None
    if weekdays:
        said += " (" + ", ".join(_DAY_LABEL[d] for d in weekdays) + ")"
    return said


def _anchor(item: dict, fallback: str) -> str:
    """The date a repeat counts from: its own date, else the day its habit began."""
    return item.get("date") or (item.get("habit") or {}).get("start") or fallback


def _occurrences(item: dict, first: str, last: str) -> list:
    """Days from `first` to `last` (inclusive) on which the repeat falls, skips removed, 40 at most."""
    rule, start = item["repeat"], _anchor(item, first)
    skipped = item.get("skip_dates") or {}
    found = []
    cursor, stop = date.fromisoformat(first), date.fromisoformat(last)
    while cursor <= stop and len(found) < 40:
        day = cursor.isoformat()
        if day not in skipped and my_tasks.occurs_on(rule, start, day):
            found.append(day)
        cursor += timedelta(days=1)
    return found


# ---- one call's view of the store ----


class _Desk:
    """The owner's list for the brain asking: the store, the brain path and today's date there."""

    def __init__(self, store, brain: str):
        self.store = store
        self.brain = brain
        zone = store.deps.tz() if store.deps.tz else None
        self.today = datetime.now(zone).date().isoformat()

    def read(self) -> dict:
        return self.store.load(self.brain)

    def items(self) -> list:
        return self.read().get("tasks", [])

    def tag_ids(self, names) -> list:
        """Ids for the given tag names, creating a tag for any name the brain does not have yet."""
        by_name = {_fold(p.get("name")): p["id"] for p in self.read().get("projects", []) if p.get("id")}
        wanted = re.split(r"[,;]+", names) if isinstance(names, str) else (names or [])
        ids = []
        for name in (str(n or "").strip() for n in wanted):
            if not name:
                continue
            key = _fold(name)
            if key not in by_name:
                made = self.store.project(self.brain, {"name": name, "color": _NEW_TAG_COLOR})
                if not made.get("ok"):
                    continue
                by_name[key] = made["project"]["id"]
            if by_name[key] not in ids:
                ids.append(by_name[key])
        return ids


def _open_desk(ctx, no_brain: str = _NO_BRAIN):
    if not ctx.vault_root:
        return None, no_brain
    store = my_tasks.current()
    if store is None:
        return None, _STORE_DOWN
    return _Desk(store, ctx.vault_root), ""


def _failed(result: dict, fallback: str) -> str:
    return "ERROR: " + str(result.get("error") or fallback)


# ---- how items read back to the model ----


def _habit_on(item: dict) -> bool:
    return bool(item.get("habit")) and not (item["habit"] or {}).get("off")


def _kind_word(item: dict) -> str:
    if item.get("kind") == "appt":
        return "lịch hẹn"
    if _habit_on(item):
        return "thói quen"
    if item.get("repeat"):
        return "việc lặp"
    return "việc"


def _is_open(item: dict) -> bool:
    """Repeats and appointments never close; a one-off is open until it is done."""
    return bool(item.get("repeat")) or item.get("kind") == "appt" or item.get("status") != "done"


def _summary(item: dict, data: dict) -> str:
    when = item.get("date") or _UNDATED
    if item.get("time"):
        when = f"{when} {item['time']}" + (f"-{item['end']}" if item.get("end") else "")
    notes = [_kind_word(item), when]
    if item.get("repeat"):
        notes.append(_say_repeat(item["repeat"]))
    if item.get("location"):
        notes.append(f"tại {item['location']}")
    reminder = str(item.get("remind") or "0")
    if item.get("kind") == "appt" and reminder not in ("", "0"):
        notes.append(f"nhắc trước {item['remind']} phút")
    tag_name = {p.get("id"): p.get("name") for p in data.get("projects", [])}
    tags = [tag_name[x] for x in my_tasks.task_tags(item) if tag_name.get(x)]
    if tags:
        notes.append("tag " + ", ".join(tags))
    if item.get("star"):
        notes.append("ưu tiên")
    if item.get("status") == "done" and not item.get("repeat"):
        notes.append("ĐÃ XONG")
    return f"\"{item.get('title')}\" ({'; '.join(notes)}) id={item.get('id')}"


def _choose(args: dict, items: list):
    """(item, "") when the id or name names exactly one item, else (None, what to tell the model)."""
    wanted = str(args.get("id") or "").strip()
    if wanted:
        candidates = [it for it in items if it.get("id") == wanted]
    else:
        query = _fold(args.get("name") or "")
        if len(query) < 2:
            return None, "ERROR: cần id hoặc name (tên việc / lịch hẹn)."
        titled = [(it, _fold(it.get("title"))) for it in items]
        candidates = [it for it, title in titled if title == query]
        if not candidates:
            candidates = [it for it, title in titled if query in title or title in query]
        candidates = [it for it in candidates if _is_open(it)] or candidates
    if len(candidates) == 1:
        return candidates[0], ""
    if not candidates:
        return None, (
            "Không thấy việc nào khớp. Hỏi lại người dùng tên chính xác, hoặc gọi op=list scope=all "
            "để xem."
        )
    menu = "\n".join(
        f"- {it['title']} ({_kind_word(it)}, {it.get('date') or _UNDATED}) id={it['id']}"
        for it in candidates[:10]
    )
    return None, "Có nhiều mục khớp, HỎI LẠI người dùng là mục nào (hoặc dùng id), đừng đoán:\n" + menu


def _desk_and_item(args: dict, ctx):
    """(desk, data, item, "") for the ops that act on one item, or (.., .., None, reason)."""
    desk, problem = _open_desk(ctx)
    if problem:
        return None, None, None, problem
    data = desk.read()
    item, reason = _choose(args, data.get("tasks", []))
    return desk, data, item, reason


# ---- op=add ----


def _op_add(args: dict, ctx) -> str:
    desk, problem = _open_desk(ctx, "ERROR: chưa xác định brain hiện tại, không thêm được việc.")
    if problem:
        return problem
    title = str(args.get("title") or "").strip()
    if not title:
        return "ERROR: thiếu title (tên việc)."
    rule = _parse_repeat(args)
    wants_habit = bool(args.get("habit"))
    is_appt = str(args.get("kind") or "") == "appt"
    try:
        day = _parse_day(args.get("date")) if _given(args, "date") else None
        start = _parse_clock(args.get("time")) if _given(args, "time") else ""
        end = _parse_clock(args.get("end")) if _given(args, "end") else ""
    except ValueError as err:
        return f"ERROR: {err}."
    # A habit or a repeat with no date starts counting today.
    if not day and (wants_habit or rule):
        day = desk.today
    new = {
        "title": title,
        "date": day,
        "time": start,
        "repeat": rule,
        "notes": args.get("notes") or "",
        "from_naota": False,
    }
    if is_appt:
        if not (day and start):
            return "ERROR: lịch hẹn cần date (YYYY-MM-DD) và time (HH:MM). Hỏi lại người dùng giờ hẹn."
        new["kind"] = "appt"
        new["end"] = end if end and end > start else _later(start, int(args.get("duration") or 60))
        new["location"] = str(args.get("location") or "")
        new["remind"] = str(args.get("remind") if _given(args, "remind") else "15")
    if wants_habit:
        if rule is None:
            new["repeat"] = dict(_DAILY)
        if not is_appt:
            new["habit"] = {"start": desk.today, "remind": "auto"}
    if _given(args, "tags"):
        new["tags"] = desk.tag_ids(args.get("tags"))
    if args.get("star") and not new["repeat"] and not is_appt:
        new["star"] = True
    made = desk.store.create(desk.brain, new)
    if not made.get("ok"):
        return _failed(made, "không thêm được")
    return "OK: đã thêm " + _summary(made["task"], desk.read()) + " vào tab Việc tôi làm, trang Việc cần làm."


# ---- op=list ----


def _row_for_repeat(item: dict, today: str, until: str, ahead: bool):
    days = _occurrences(item, today, until)
    if not days:
        return None
    box = "x" if days[0] == today and today in (item.get("done_dates") or {}) else " "
    when = ", ".join(days[:7]) if ahead else (item.get("time") or "")
    extra = f", {when}" if when else ""
    if _habit_on(item):
        streak = my_tasks.habit_state(item, today)
        extra += f", thói quen chuỗi {streak['cur']} ngày"
        if streak["frozen"]:
            extra += ", ĐANG ĐÓNG BĂNG"
    return f"- [{box}] {item['title']} ({_kind_word(item)} {_say_repeat(item['repeat'])}{extra}) id={item['id']}"


def _row_for_appt(item: dict, today: str, until: str):
    day = item.get("date")
    if not day or not today <= day <= until:
        return None
    place = f", {item['location']}" if item.get("location") else ""
    span = f"{item.get('time', '')}-{item.get('end', '')}"
    return f"- {item['title']} (lịch hẹn {day} {span}{place}) id={item['id']}"


def _row_for_task(item: dict, today: str, until: str, ahead: bool):
    if item.get("status") == "done":
        return None
    day = item.get("date") or ""
    if day > (until if ahead else today):
        return None
    tail = f" {item['time']}" if item.get("time") else ""
    if day and day < today:
        tail += " QUÁ HẠN"
    if item.get("star"):
        tail += ", ưu tiên"
    return f"- [ ] {item['title']} ({day or _UNDATED}{tail}) id={item['id']}"


def _op_list(args: dict, ctx) -> str:
    desk, problem = _open_desk(ctx)
    if problem:
        return problem
    data = desk.read()
    today = desk.today
    scope = _fold(args.get("scope") or "today")
    query = _fold(args.get("name") or args.get("query") or "")
    items = [it for it in data.get("tasks", []) if not query or query in _fold(it.get("title"))]
    if scope == "all":
        rows = ["- " + _summary(it, data) for it in items if _is_open(it)]
        return f"Tất cả việc, lịch hẹn và thói quen đang mở ({len(rows)}):\n" + ("\n".join(rows) or "(không có)")
    ahead = scope == "upcoming"
    until = today
    if ahead:
        try:
            span = min(60, max(1, int(args.get("days") or 7)))
        except (TypeError, ValueError):
            span = 7
        until = (date.fromisoformat(today) + timedelta(days=span)).isoformat()
    rows = []
    for it in items:
        if it.get("repeat"):
            row = _row_for_repeat(it, today, until, ahead)
        elif it.get("kind") == "appt":
            row = _row_for_appt(it, today, until)
        else:
            row = _row_for_task(it, today, until, ahead)
        if row is not None:
            rows.append(row)
    head = f"Việc và lịch hẹn từ {today} đến {until}" if ahead else f"Việc của người dùng hôm nay {today}"
    return head + ":\n" + ("\n".join(rows) or "(không có)")


# ---- op=update ----


class _Edit:
    """The patch for one item being built up, plus the names of what changed (for the reply)."""

    def __init__(self, item: dict, today: str):
        self.item = item
        self.today = today
        self.patch = {"id": item["id"]}
        self.changed = []

    def put(self, key: str, value, label: str = "") -> None:
        self.patch[key] = value
        if label:
            self.changed.append(label)

    def now(self, key: str):
        """The value the item will have once saved: patched if touched, else the stored one."""
        return self.patch[key] if key in self.patch else self.item.get(key)

    def empty(self) -> bool:
        return len(self.patch) == 1


def _edit_repeat(args: dict, edit: _Edit) -> str:
    item = edit.item
    if _given(args, "repeat"):
        rule = _parse_repeat(args)
        edit.put("repeat", rule, "lặp")
        if rule and not (edit.patch.get("date") or item.get("date")):
            edit.put("date", edit.today)
        if not rule and item.get("habit"):
            edit.put("habit", None)
        return ""
    if not (_given(args, "every") or _given(args, "days")):
        return ""
    current = dict(item.get("repeat") or {})
    if not current:
        return "ERROR: mục này không lặp; truyền repeat (day|week|month|year) để bật lặp."
    days = args.get("days") if _given(args, "days") else ",".join(_DAY_LABEL[d] for d in current.get("days") or [])
    rebuilt = {"repeat": current["unit"], "every": args.get("every") or current.get("n"), "days": days}
    edit.put("repeat", _parse_repeat(rebuilt), "lặp")
    return ""


def _edit_as_appt(args: dict, edit: _Edit, asked_kind: str) -> str:
    """An appointment needs a day and a start, and an end after the start."""
    item = edit.item
    start = edit.now("time")
    if not edit.now("date") or not start:
        return (
            "ERROR: lịch hẹn cần ngày và giờ bắt đầu. Hỏi lại người dùng giờ hẹn rồi gọi lại với date "
            "và time."
        )
    end = edit.now("end") or ""
    duration = int(args.get("duration") or 0)
    if duration:
        edit.put("end", _later(start, duration))
    elif not end or end <= start:
        old_start, old_end = item.get("time"), item.get("end")
        kept = _to_minutes(old_end) - _to_minutes(old_start) if old_start and old_end and old_end > old_start else 60
        edit.put("end", _later(start, kept))
    if asked_kind == "appt" and "remind" not in edit.patch and not str(item.get("remind") or "").isdigit():
        edit.put("remind", "15")
    if item.get("habit"):
        edit.put("habit", None)  # appointments do not carry habits
    if item.get("star"):
        edit.put("star", False)  # the star marks one-off tasks only
    return ""


def _edit_habit(args: dict, edit: _Edit, kind: str) -> str:
    item = edit.item
    if not args.get("habit"):
        if item.get("habit"):
            edit.put("habit", dict(item["habit"], off=True))
        return ""
    if kind == "appt":
        return "ERROR: lịch hẹn không bật thói quen được; đổi kind=task trước."
    if not edit.now("repeat"):
        edit.put("repeat", dict(_DAILY))
        edit.patch.setdefault("date", item.get("date") or edit.today)
    revived = {k: v for k, v in (item.get("habit") or {}).items() if k != "off"}
    edit.put("habit", revived or {"start": edit.today, "remind": "auto"})
    return ""


def _op_update(args: dict, ctx) -> str:
    """Change only the fields that were passed, on exactly one item."""
    desk, _data, item, reason = _desk_and_item(args, ctx)
    if item is None:
        return reason
    edit = _Edit(item, desk.today)
    try:
        if _given(args, "title") and str(args["title"]).strip():
            edit.put("title", str(args["title"]).strip(), "tên")
        for key, label, parse in (("date", "ngày", _parse_day), ("time", "giờ", _parse_clock),
                                  ("end", "giờ kết thúc", _parse_clock)):
            if _given(args, key):
                edit.put(key, parse(args[key]), label)
    except ValueError as err:
        return f"ERROR: {err}."
    problem = _edit_repeat(args, edit)
    if problem:
        return problem
    for key, label in (("location", "địa điểm"), ("notes", "ghi chú")):
        if _given(args, key):
            edit.put(key, str(args[key] or ""), label)
    if _given(args, "remind"):
        edit.put("remind", str(args["remind"] or "0"), "nhắc trước")
    if _given(args, "tags"):
        edit.put("tags", desk.tag_ids(args["tags"]), "tag")
    asked_kind = str(args.get("kind") or "")
    if asked_kind in ("task", "appt") and asked_kind != (item.get("kind") or "task"):
        edit.put("kind", asked_kind, "loại (" + ("lịch hẹn" if asked_kind == "appt" else "việc") + ")")
    kind = edit.patch.get("kind") or item.get("kind") or "task"
    if kind == "appt":
        problem = _edit_as_appt(args, edit, asked_kind)
        if problem:
            return problem
    if _given(args, "habit"):
        problem = _edit_habit(args, edit, kind)
        if problem:
            return problem
        edit.changed.append("thói quen")
    if _given(args, "star"):
        if args.get("star") and (edit.now("repeat") or kind == "appt"):
            return (
                "ERROR: chỉ việc một lần mới gắn sao ưu tiên được (việc lặp, thói quen và lịch hẹn "
                "thì không)."
            )
        edit.put("star", bool(args.get("star")), "ưu tiên")
    status = str(args.get("status") or "")
    toggles = status in ("done", "open")
    if toggles and item.get("repeat"):  # before anything is saved
        return (
            "ERROR: việc lặp thì dùng op=check / uncheck với date, hoặc op=skip để bỏ qua một lần. "
            "Chưa sửa gì."
        )
    if edit.empty() and not toggles:
        return (
            "ERROR: không có gì để sửa. Truyền trường cần đổi (title, date, time, end, kind, repeat, "
            "location, remind, notes, tags, habit, star, status)."
        )
    saved = {"ok": True, "task": item} if edit.empty() else desk.store.update(desk.brain, edit.patch)
    if not saved.get("ok"):
        return _failed(saved, "không sửa được")
    if toggles:
        saved = desk.store.check(desk.brain, item["id"], "", "naota", status == "done")
        edit.changed.append("đã xong" if status == "done" else "mở lại")
    return "OK: đã sửa " + ", ".join(edit.changed) + ". Bây giờ: " + _summary(saved["task"], desk.read())


# ---- op=delete, op=skip, op=check/uncheck ----


def _op_delete(args: dict, ctx) -> str:
    desk, data, item, reason = _desk_and_item(args, ctx)
    if item is None:
        return reason
    before = _summary(item, data)
    gone = desk.store.delete(desk.brain, item["id"])
    if not gone.get("ok"):
        return _failed(gone, "không xoá được")
    series = " (cả chuỗi lặp; muốn bỏ một lần thôi thì dùng op=skip)" if item.get("repeat") else ""
    return f"OK: đã xoá {before}{series}."


def _op_skip(args: dict, ctx) -> str:
    """Leave out one occurrence: the date given, or else the next one not yet ticked."""
    desk, _data, item, reason = _desk_and_item(args, ctx)
    if item is None:
        return reason
    if not item.get("repeat"):
        return (
            "ERROR: chỉ việc lặp hoặc lịch hẹn lặp mới bỏ qua một lần được. Việc một lần thì dời ngày "
            "(op=update date) hoặc xoá."
        )
    today = desk.today
    try:
        day = _parse_day(args.get("date")) if _given(args, "date") else None
    except ValueError as err:
        return f"ERROR: {err}."
    if not day:
        horizon = (date.fromisoformat(today) + timedelta(days=400)).isoformat()
        ticked = item.get("done_dates") or {}
        day = next((d for d in _occurrences(item, today, horizon) if d not in ticked), None)
    if not day or not my_tasks.occurs_on(item["repeat"], _anchor(item, today), day):
        return f"ERROR: \"{item['title']}\" không có lần nào vào ngày {day or '(không tìm thấy lần tới)'}."
    skips = {**(item.get("skip_dates") or {}), day: 1}
    saved = desk.store.update(desk.brain, {"id": item["id"], "skip_dates": skips})
    if not saved.get("ok"):
        return _failed(saved, "không bỏ qua được")
    return f"OK: đã bỏ qua \"{item['title']}\" ngày {day} (tính là đã xử lý, không tính lửa). Lịch lặp giữ nguyên."


def _op_tick(args: dict, ctx, done: bool) -> str:
    desk, _data, item, reason = _desk_and_item(args, ctx)
    if item is None:
        return reason
    if item.get("kind") == "appt":
        return "ERROR: lịch hẹn không cần tích, nó tự qua khi hết giờ."
    repeats = bool(item.get("repeat"))
    try:
        day = (_parse_day(args.get("date")) if _given(args, "date") else None) or desk.today
    except ValueError as err:
        return f"ERROR: {err}."
    saved = desk.store.check(desk.brain, item["id"], day if repeats else "", "naota", done)
    if not saved.get("ok"):
        return _failed(saved, "không tích được")
    title = item["title"]
    if not done:
        return f"OK: đã bỏ tích \"{title}\"" + (f" ngày {day}." if repeats else ".")
    if repeats and item.get("habit"):
        streak = my_tasks.habit_state(saved["task"], desk.today)["cur"]
        return (
            f"OK: đã tích \"{title}\" ngày {day} (Naota tích theo lời người dùng, họ bỏ tích "
            f"được trên trang Việc cần làm). Chuỗi giữ lửa: {streak} ngày."
        )
    return f"OK: đã đánh dấu xong \"{title}\"."


# ---- who may change the list ----

# A notice is not an assignment. Webhooks (a new POS order), customer bots (a new Messenger contact) and background
# jobs once announced events by adding them to the Mine tab, which soon held dozens of "Xử lý đơn mới..." rows.
# That tab is only for work the owner hands out, so every op that writes to it must run inside the owner's own
# live turn.
NOT_OWNER = (
    "REFUSED: the Mine tab holds only the owner's own tasks, added when the owner asks in a live chat. This "
    "run is not that (a background job, a reminder, a webhook event or a customer chatbot), so nothing was "
    "changed. To tell the owner about an event (a new order, a new customer), write it in your final answer: "
    "it reaches the owner's notifications by itself. Work for Naota to do goes to naota_task."
)


def owner_turn_refusal() -> str:
    """ "" when the current turn belongs to the owner, else the refusal text for the model.

    Dashboard and the owner's channels mark their turns `la_chu`; a background job marks its turn `job`. Customer
    bots, team steps and background runs carry neither mark the right way. When no turn is bound at all, the call
    comes from the owner's chat on an engine that cannot carry a turn yet (Grok Build, Antigravity) and is let
    through; webhook runs bind a turn of their own (`reminders._run_task`) precisely so they never look like that.
    """
    try:
        import turn_context

        turn = turn_context.current()
    except Exception:  # running outside the server, e.g. the plugin under test by itself
        return ""
    if turn is None:
        return ""
    return "" if turn.get("la_chu") and not turn.get("job") else NOT_OWNER


# ---- registration and dispatch ----

_OPS = {
    "add": _op_add,
    "list": _op_list,
    "update": _op_update,
    "delete": _op_delete,
    "skip": _op_skip,
    "check": lambda args, ctx: _op_tick(args, ctx, True),
    "uncheck": lambda args, ctx: _op_tick(args, ctx, False),
}
_READ_ONLY_OPS = ("list",)
WRITE_OPS = tuple(op for op in _OPS if op not in _READ_ONLY_OPS)

_ABOUT = (
    "Việc, lịch hẹn và thói quen của CHÍNH người dùng (tab Việc tôi làm trên trang Việc cần làm). Thứ gì "
    "người dùng sửa được trên trang thì tool này cũng sửa được. "
    "op=add: thêm mới (title; date YYYY-MM-DD, time HH:MM; repeat day|week|month|year, every, days "
    "'T3,T5' khi lặp theo tuần; habit=true để giữ lửa một thói quen; kind=appt cho lịch hẹn, kèm end "
    "HH:MM hoặc duration tính bằng phút, location, remind tính bằng phút; tags 'Bán hàng, Ebook'; "
    "star=true cho một việc một lần cần ưu tiên hôm nay). "
    "op=list: scope=today (mặc định) | upcoming (days ngày tới) | all, name để lọc. "
    "op=update: sửa MỘT mục theo id hoặc name, chỉ truyền những trường cần đổi: title, date (none để "
    "bỏ ngày), time, end, duration, kind task|appt (đổi việc lặp thành lịch hẹn và ngược lại), repeat "
    "(none để thôi lặp), every, days, location, remind, notes, tags, habit true|false, star, status "
    "done|open. "
    "op=delete: xoá một mục (việc lặp thì xoá cả chuỗi). op=skip: bỏ qua một lần của việc lặp (date, "
    "mặc định là lần tới). "
    "op=check / uncheck: CHỈ khi người dùng NÓI RÕ là đã làm xong (ví dụ 'đọc sách xong rồi'); câu mơ "
    "hồ thì KHÔNG tích. "
    "Nhiều mục cùng khớp thì tool trả danh sách: hỏi lại người dùng, đừng đoán. "
    "Việc do Naota làm thì dùng naota_task hoặc naota_schedule, KHÔNG dùng tool này. "
    "Only for what the OWNER asks in a live chat: never add a task to notify the owner of an event (a "
    "new order, a new customer, a webhook); a background job, a reminder, a webhook run or a customer "
    "bot cannot change this list."
)

# Parameter name -> JSON schema type, or a full schema when it is an enum. Order is the order the model sees.
_PARAMS = (
    ("op", {"type": "string", "enum": list(_OPS)}),
    ("id", "string"),
    ("name", "string"),
    ("title", "string"),
    ("date", "string"),
    ("time", "string"),
    ("end", "string"),
    ("duration", "integer"),
    ("kind", {"type": "string", "enum": ["task", "appt"]}),
    ("repeat", {"type": "string", "enum": ["none", *_UNIT_WORD]}),
    ("every", "integer"),
    ("days", "string"),
    ("habit", "boolean"),
    ("location", "string"),
    ("remind", "string"),
    ("notes", "string"),
    ("tags", "string"),
    ("star", "boolean"),
    ("status", {"type": "string", "enum": ["done", "open"]}),
    ("scope", {"type": "string", "enum": ["today", "upcoming", "all"]}),
)


def _schema() -> dict:
    props = {name: spec if isinstance(spec, dict) else {"type": spec} for name, spec in _PARAMS}
    return {"type": "object", "properties": props, "required": ["op"]}


async def _chay(args, ctx) -> str:
    args = args or {}
    op = str(args.get("op") or "").strip().lower()
    handler = _OPS.get(op)
    if handler is None:
        return "ERROR: op phải là add, list, update, delete, skip, check hoặc uncheck."
    if op in WRITE_OPS:
        refused = owner_turn_refusal()
        if refused:
            return refused
    return handler(args, ctx)


def register(ctx):
    ctx.register_tool(
        "naota_mytask",
        _ABOUT,
        _chay,
        schema=_schema(),
        # Listing is allowed even to a read-only run (a reminder at `suggest`); each op that writes needs `safe`.
        # An op left out of this map would fall back to the strictest level.
        min_mode="readonly",
        op_modes={op: ("readonly" if op in _READ_ONLY_OPS else "safe") for op in _OPS},
        emoji="✅",
    )
