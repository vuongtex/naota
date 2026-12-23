"""naota_mytask: lets the chatting AI read and edit the owner's own tasks, appointments and habits.

The task store is not imported here. The integrator hands it in with wire(); see cach-noi.md.
Replies are always Vietnamese because the reader is the AI, not the owner.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone, tzinfo

TOOL = "naota_mytask"
OPS = ("add", "list", "update", "delete", "skip", "check", "uncheck")
# Every op is declared: the host lifts an undeclared op to the highest level (G2).
OP_MODES = {op: ("readonly" if op == "list" else "safe") for op in OPS}
SCOPES = ("today", "upcoming", "all")

UPCOMING_DEFAULT = 7      # imposed
UPCOMING_MAX = 60         # imposed
OCCURRENCE_DATES = 7      # imposed: dates listed per repeating item in "upcoming"
AMBIGUOUS_MAX = 10        # imposed: items shown when a name matches several
APPT_DEFAULT_MINUTES = 60 # imposed
REMIND_DEFAULT = "15"     # imposed, stored as text
TAG_COLOR = "#3b82f6"     # imposed
LIST_CAP = 200            # imposed floor, chosen as the cap (quyet-dinh.md)
APPT_MIN_MINUTES = 5      # imposed
MIN_QUERY = 2             # chosen: shortest partial name (thu_con_so.py)
MIN_TITLE = 5             # chosen: shortest item name looked for inside a sentence (thu_con_so.py)
SCAN_DAYS = 1462          # chosen: four years, reaches a yearly 29 February (thu_con_so.py)
LAST_MINUTE = 23 * 60 + 59

DESCRIPTION = """Danh sách RIÊNG của chủ ở tab Việc của tôi: việc, lịch hẹn, thói quen. Chỉ ghi khi chủ nhờ ngay trong lượt chat này.

KHÔNG dùng để:
- ghi việc của Naota (việc bạn sẽ làm, việc nền, nhắc tự chạy): đó là naota_task, naota_schedule.
- báo tin cho chủ: viết thẳng vào câu trả lời.
- tick vì đoán: chỉ check khi chủ NÓI đã làm xong.

Chọn mục bằng id (lấy từ list) hoặc name. Kết quả báo có nhiều mục giống nhau thì không chọn đại: hỏi chủ, rồi gọi lại bằng id.

op:
- list: scope=today (mặc định, gồm cả quá hạn và chưa hẹn ngày) | upcoming (days = số ngày, mặc định 7) | all. name để lọc.
- add: title. Tùy chọn: date YYYY-MM-DD, time HH:MM, repeat day|week|month|year, every (bước lặp), days (các thứ, "T3,T5"), habit, tags ("a, b"), star, notes. Lịch hẹn: kind=appt, bắt buộc date và time; thêm end hoặc duration (phút), location, remind (số phút nhắc trước, "0" là không nhắc). Thiếu ngày giờ thì hỏi chủ, không đoán.
- update: id hoặc name, kèm đúng các trường cần đổi (title là tên mới). Muốn xoá date, time, repeat, notes, location, tags thì gửi "none", đừng để rỗng. status=done|open chỉ cho việc một lần.
- check, uncheck: việc một lần thì cả việc; việc lặp và thói quen thì theo date (mặc định hôm nay).
- skip: bỏ qua MỘT lần của mục lặp (date, mặc định lần sắp tới). "Tuần này bỏ buổi X" là skip, không phải delete.
- delete: xoá hẳn; mục lặp là xoá CẢ chuỗi.

Kết quả mở đầu bằng OK:, ERROR: hoặc REFUSED:. Không phải OK thì việc chưa xong: đọc lý do, đừng nói với chủ là đã làm."""

_TEXT = {"type": "string"}
SCHEMA = {
    "type": "object",
    "properties": {
        "op": {"type": "string", "enum": list(OPS)},
        "id": _TEXT, "name": _TEXT, "title": _TEXT, "date": _TEXT, "time": _TEXT, "end": _TEXT,
        "duration": {"type": "integer"},
        "kind": {"type": "string", "enum": ["task", "appt"]},
        "repeat": {"type": "string", "enum": ["none", "day", "week", "month", "year"]},
        "every": {"type": "integer"},
        "days": _TEXT,
        "habit": {"type": "boolean"},
        "location": _TEXT, "remind": _TEXT, "notes": _TEXT, "tags": _TEXT,
        "star": {"type": "boolean"},
        "status": {"type": "string", "enum": ["done", "open"]},
        "scope": {"type": "string", "enum": list(SCOPES)},
    },
    "required": ["op"],
}

WHERE_TASK = "Mục này nằm ở tab Việc của tôi, trang Nhiệm vụ."
WHERE_APPT = "Mục này nằm ở tab Việc của tôi, trang Nhiệm vụ; xem trên lịch của tab đó."
HOW_ALL = "Gọi op=list scope=all để xem mọi mục đang mở kèm mã."
REFUSAL = (
    "REFUSED: Không có gì bị đổi. naota_mytask chỉ ghi được trong lượt chat trực tiếp của chủ; "
    "lượt này là việc nền, nhắc hẹn, webhook, bot khách hoặc bước của nhóm trợ lý. "
    "Muốn chủ biết tin: viết vào câu trả lời cuối của lượt này, nó tự tới chuông của chủ. "
    "Việc cần Naota tự làm: dùng naota_task hoặc naota_schedule. Xem danh sách (op=list) thì vẫn được."
)

WEEKDAYS = ("Chủ nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy")
_UNIT_WORD = {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}
_UNITS = {
    "day": "day", "daily": "day", "ngay": "day", "hang ngay": "day",
    "week": "week", "weekly": "week", "tuan": "week", "hang tuan": "week",
    "month": "month", "monthly": "month", "thang": "month", "hang thang": "month",
    "year": "year", "yearly": "year", "nam": "year", "hang nam": "year",
}
_CLEAR = {"none", "khong", "khong co", "no", "null", "xoa", "bo", "clear", "remove", "-"}
_NO_FIRST = {"khong", "khoi", "dung", "no", "none", "never", "off", "tat", "bo", "false"}  # opens a "no reminder"
_REMIND_UNITS = {**dict.fromkeys(("h", "gio", "tieng", "hour", "hours", "hr", "hrs"), 60),
                 **dict.fromkeys(("ngay", "day", "days"), 1440)}
_YES = {"true", "1", "yes", "y", "co", "bat", "on", "dung"}
_WEEKDAY_KEYS = {}
for _index, _names in enumerate((
    "cn chunhat sun sunday", "t2 thu2 thuhai mon monday", "t3 thu3 thuba tue tues tuesday",
    "t4 thu4 thutu wed wednesday", "t5 thu5 thunam thu thur thurs thursday",
    "t6 thu6 thusau fri friday", "t7 thu7 thubay sat saturday",
)):
    for _key in _names.split():
        _WEEKDAY_KEYS[_key] = _index

_wired = {"port": None, "turn": None, "clock": None}


def wire(port=None, turn=None, clock=None):
    """Hand in the task store port, the turn probe and (for tests) a clock returning aware UTC time."""
    _wired.update(port=port, turn=turn, clock=clock)


class _Stop(Exception):
    """Carries an error reply out of nested helpers. Raised only before any write."""


def _norm(text):
    """Fold case, Vietnamese marks, the letter d-with-stroke and extra spaces (H8, G11)."""
    folded = unicodedata.normalize("NFD", str(text or "").lower().replace("đ", "d"))
    return " ".join("".join(ch for ch in folded if not unicodedata.combining(ch)).split())


def _int(value, default):
    if isinstance(value, bool):
        return default
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError, OverflowError):
        return default


def _flag(value):
    if isinstance(value, (bool, int, float)):
        return bool(value)
    return _norm(value) in _YES


def _wants_clear(value):
    return _norm(value) in _CLEAR


def _weekdays(text):
    """Weekday numbers (0 is Sunday) from any common spelling; unknown words are dropped (H12, G13)."""
    found = set()
    for token in re.split(r"[,;/]", str(text or "")):
        number = _WEEKDAY_KEYS.get(_norm(token).replace(" ", "").replace(".", ""))
        if number is not None:
            found.add(number)
    return sorted(found)


# Blank means "clear it" for these three, but only when the call changes nothing else (G8).
_BLANK_CLEARS = {"notes": "ghi chú", "location": "chỗ hẹn", "tags": "tag"}


def _clean(op, args):
    """Drop the parameters an AI padded with "" or 0; returns (args, whether any was dropped)."""
    kept, padded = {}, False
    for key, value in args.items():
        if isinstance(value, (list, tuple, set)):
            value = ", ".join(str(item) for item in value if item is not None)
        if value is None:
            continue
        blank = isinstance(value, str) and not value.strip()
        if key in ("every", "duration"):
            number = _int(value, 0)
            blank = number == 0 or (key == "duration" and number < 0)
        elif key == "days":
            # For "upcoming" a 0 is a day count and becomes 1; elsewhere it names no weekday.
            blank = blank or (op != "list" and (_norm(value) == "0" or _wants_clear(value)))
        elif key != "remind" and not isinstance(value, (str, bool)):
            blank = value == 0  # remind 0 is a real answer: no reminder (G5)
        if not blank:
            kept[key] = value
        elif key in _BLANK_CLEARS:
            kept[key] = ""
        else:
            padded = True
    return kept, padded


def _words(text):
    """Folded text with punctuation gone and a space at both ends, for whole-word containment."""
    return " " + " ".join(re.findall(r"[^\W_]+", _norm(text))) + " "


def _is_time(value):
    return isinstance(value, str) and re.fullmatch(r"\d{2}:\d{2}", value) is not None


def _minutes(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:])


def _hhmm(minutes):
    minutes = min(minutes, LAST_MINUTE)  # an appointment never spills into the next day (H2)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _span_minutes(start, end):
    """Length of a stored start/end pair, 0 when there is no usable pair."""
    if _is_time(start) and _is_time(end) and _minutes(end) > _minutes(start):
        return _minutes(end) - _minutes(start)
    return 0


def _rule(task):
    rule = task.get("repeat")
    return rule if isinstance(rule, dict) and rule.get("unit") in _UNIT_WORD else None


def _is_appt(task):
    return task.get("kind") == "appt"


def _habit(task):
    habit = task.get("habit")
    return habit if isinstance(habit, dict) else None


def _habit_on(task):
    habit = _habit(task)
    return bool(habit) and not habit.get("off") and not _is_appt(task) and _rule(task) is not None


def _is_open(task):
    """Repeating items and appointments never close; a one-off closes when done (G6)."""
    return _rule(task) is not None or _is_appt(task) or task.get("status") != "done"


def _marked(table, day):
    """True when a per-day table (done_dates, skip_dates) has the day as a key, whatever its value."""
    return day in (table or ())


def _kind_word(task):
    if _is_appt(task):
        return "lịch hẹn lặp" if _rule(task) else "lịch hẹn"
    if _habit_on(task):
        return "thói quen"
    return "việc lặp" if _rule(task) else "việc"


def _rule_words(rule):
    if not rule:
        return "không lặp"
    step = max(1, _int(rule.get("n"), 1))
    unit = _UNIT_WORD[rule["unit"]]
    words = f"lặp hằng {unit}" if step == 1 else f"lặp mỗi {step} {unit}"
    days = [d for d in (rule.get("days") or []) if isinstance(d, int) and 0 <= d <= 6]
    if rule["unit"] == "week" and days:
        words += " vào " + ", ".join(WEEKDAYS[d] for d in days)
    return words


def _weekday_name(day):
    return WEEKDAYS[(date.fromisoformat(day).weekday() + 1) % 7]


def _zone(tz):
    """Owner's zone from a tzinfo, a zone name or an offset like +07:00; None means machine time (G1)."""
    if isinstance(tz, tzinfo):
        return tz
    text = str(tz or "").strip()
    if not text:
        return None
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(text)
    except Exception:  # Windows often ships no zone data
        pass
    match = re.fullmatch(r"(?:UTC|GMT)?\s*([+-])(\d{1,2})(?::?(\d{2}))?", text, re.IGNORECASE)
    if not match:
        return None
    offset = timedelta(hours=int(match[2]), minutes=int(match[3] or 0))
    return timezone(-offset if match[1] == "-" else offset)


def _today(tz):
    clock = _wired["clock"]
    now = clock() if clock else datetime.now(timezone.utc)
    return now.astimezone(_zone(tz)).date().isoformat()


def _turn_kind(ctx):
    """'owner', 'other' or 'unknown'. Unknown passes: some engines cannot carry turn data yet (H16)."""
    probe = _wired["turn"]
    if probe is None:
        return "unknown"
    try:
        mark = probe(ctx)
    except Exception:  # plugin run outside the server (G15)
        return "unknown"
    if isinstance(mark, dict):
        if "owner" not in mark and "background" not in mark:
            return "unknown"
        # A background job is background even when the owner pressed Run (G15).
        return "owner" if mark.get("owner") and not mark.get("background") else "other"
    return mark if mark in ("owner", "other") else "unknown"


class _Run:
    """One tool call against one brain: the loaded store, today's date and the port."""

    def __init__(self, port, brain, today, padded=False):
        self.port, self.brain, self.today, self.padded = port, brain, today, padded
        data = port.load(brain) or {}
        self.tasks = [t for t in (data.get("tasks") or []) if isinstance(t, dict)]
        self.tags = [p for p in (data.get("projects") or []) if isinstance(p, dict)]

    # ---- parsing -------------------------------------------------------

    def day(self, text, field="date"):
        value = str(text).strip()
        if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) and self.port.valid("date", value)):
            raise _Stop(f'{field} phải là ngày dạng YYYY-MM-DD, nhận được "{text}". Hỏi lại chủ, không đoán.')
        return value

    def clock(self, text, field="time"):
        match = re.fullmatch(r"(\d{1,2}):(\d{2})", str(text).strip())
        value = f"{int(match[1]):02d}:{match[2]}" if match else ""
        if not (match and self.port.valid("time", value)):
            raise _Stop(f'{field} phải là giờ dạng HH:MM, nhận được "{text}". Hỏi lại chủ, không đoán.')
        return value

    def end_for(self, start, end_arg, duration_arg, fallback):
        """End time: a given end after the start, else the given minutes, else the fallback length."""
        if end_arg is not None and str(end_arg).strip() and not _wants_clear(end_arg):
            end = self.clock(end_arg, "end")
            if _minutes(end) > _minutes(start):
                return end  # an end that is not after the start counts as not given (G5)
        # _clean already dropped a zero, blank or negative duration.
        length = max(_int(duration_arg, 0), APPT_MIN_MINUTES) if duration_arg is not None else fallback
        return _hhmm(_minutes(start) + length) if length else ""

    def rule_from(self, args, old):
        """(changed, rule) from repeat/every/days, keeping the untouched parts of the old rule (H4)."""
        has_unit, has_step, has_days = (args.get(key) is not None for key in ("repeat", "every", "days"))
        if not (has_unit or has_step or has_days):
            return False, old
        if has_unit:
            unit = _UNITS.get(_norm(args["repeat"]))
            if not unit:
                return True, None  # "none" or an unknown word means no repeat (G13)
        elif not old:
            if not has_days and _int(args["every"], 1) <= 1:
                return False, None  # a step of 1 says nothing on an item that does not repeat (H4)
            raise _Stop("Mục này chưa lặp nên chưa dùng được days hay every. "
                        "Nói cách lặp trước: repeat=day, week, month hoặc year (lặp theo thứ là repeat=week kèm days).")
        else:
            unit = old["unit"]
        same = bool(old) and old["unit"] == unit
        step = max(1, _int(old.get("n"), 1)) if same else 1
        if has_step:
            step = max(1, _int(args["every"], 1))
        days = list(old.get("days") or []) if same and unit == "week" else []
        if has_days and unit == "week":
            parsed = _weekdays(args["days"])
            if not parsed and not has_unit:
                raise _Stop(f'Không hiểu thứ nào trong "{args["days"]}". Viết kiểu "T3,T5" hoặc "thứ ba, thứ năm".')
            days = parsed or days
        elif has_days and not has_unit:
            raise _Stop(f"Mục này đang {_rule_words(old)}, days không có tác dụng. "
                        "Muốn lặp theo thứ thì đưa repeat=week kèm days.")
        return True, {"unit": unit, "n": step, "days": days}

    def tag_ids(self, text):
        """Tag ids for a comma or semicolon list of names; unknown names are created (H11, G12)."""
        ids, seen, failed = [], set(), []
        for raw in re.split(r"[,;]", str(text or "")):
            name = " ".join(raw.split())
            key = _norm(name)
            if not key or key in seen:
                continue
            seen.add(key)
            tag = next((p for p in self.tags if _norm(p.get("name")) == key), None)
            if tag is None:
                made = self.port.new_tag(self.brain, name, TAG_COLOR)
                made = made if isinstance(made, dict) else {}
                tag = made.get("tag") if made.get("ok") else None
                if not isinstance(tag, dict) or tag.get("id") is None:
                    failed.append(name)  # one refused tag does not block the others
                    continue
                self.tags.append(tag)
            ids.append(tag["id"])
        return ids, failed

    # ---- store helpers -------------------------------------------------

    def must(self, result, action):
        result = result if isinstance(result, dict) else {}
        if not result.get("ok"):
            reason = str(result.get("error") or "").strip()
            raise _Stop(f"Kho việc từ chối: {reason}" if reason else
                        f"Kho việc không {action} được và không nêu lý do. Thử lại sau.")
        return result

    def occurs(self, task, day):
        anchor = task.get("date") or (_habit(task) or {}).get("start") or self.today
        return bool(self.port.occurs(_rule(task), anchor, day))

    def days_ahead(self, count):
        first = date.fromisoformat(self.today)
        return [(first + timedelta(days=i)).isoformat() for i in range(count)]

    def tag_names(self, task):
        names = {p.get("id"): p.get("name") for p in self.tags}
        return [str(names[i]) for i in (self.port.tags_of(task) or []) if names.get(i)]

    # ---- wording -------------------------------------------------------

    def line(self, task):
        """Everything the AI needs to restate one item to the owner (G7)."""
        rule = _rule(task)
        day = task.get("date")
        parts = [f'"{task.get("title") or ""}"', _kind_word(task)]
        parts.append((f"từ {day}" if rule else str(day)) if day else "chưa hẹn ngày")
        parts += self.detail(task)
        if rule:
            parts.append(_rule_words(rule))
        if _is_appt(task):
            minutes = _int(task.get("remind"), 0)
            parts.append(f"nhắc trước {minutes} phút" if minutes > 0 else "không nhắc trước")
        tags = self.tag_names(task)
        if tags:
            parts.append("tag: " + ", ".join(tags))
        return " | ".join(parts + self.tail(task))

    def detail(self, task):
        """Time range and place."""
        parts = []
        if task.get("time"):
            end = task.get("end")
            parts.append(f'{task["time"]}-{end}' if end else str(task["time"]))
        if task.get("location"):
            parts.append(f'tại {task["location"]}')
        return parts

    def tail(self, task):
        parts = []
        if task.get("star"):
            parts.append("★ ưu tiên")
        if not _rule(task) and not _is_appt(task) and task.get("status") == "done":
            parts.append("đã xong")
        return parts + [f'mã: {task.get("id")}']

    def brief(self, task):
        day = task.get("date") or "chưa hẹn ngày"
        return f'- "{task.get("title") or ""}" | {_kind_word(task)} | {day} | mã: {task.get("id")}'

    # ---- choosing one item (H8 to H10, G11) ----------------------------

    def pick(self, args):
        """Return (task, selector key) or stop without changing anything."""
        task_id = str(args.get("id") or "").strip()
        if task_id:  # an id is exact and wins over any name
            for task in self.tasks:
                if str(task.get("id")) == task_id:
                    return task, "id"
            raise _Stop(f'Không thấy mục nào có mã "{task_id}". {HOW_ALL}')
        key = next((k for k in ("name", "title") if str(args.get(k) or "").strip()), None)
        if key is None:
            raise _Stop("Cần id hoặc name để biết chủ nói mục nào. " + HOW_ALL)
        raw = str(args[key]).strip()
        query = _norm(raw)
        found = [t for t in self.tasks if _norm(t.get("title")) == query]
        if not found:
            if len(query) < MIN_QUERY:
                raise _Stop(f'Tên "{raw}" quá ngắn để biết là mục nào. Hỏi chủ tên rõ hơn, hoặc dùng id. {HOW_ALL}')
            # The AI may copy the owner's whole sentence into name; both ways of matching count
            # together, so two candidates always lead to a question (H10).
            sentence = _words(raw) if key == "name" else ""
            found = [t for t in self.tasks if query in _norm(t.get("title"))
                     or (len(_words(t.get("title"))) - 2 >= MIN_TITLE and _words(t.get("title")) in sentence)]
        found = [t for t in found if _is_open(t)] or found  # an open item beats a finished one
        if not found:
            raise _Stop(f'Không thấy mục nào tên giống "{raw}". {HOW_ALL}')
        if len(found) > 1:
            rows = [self.brief(t) for t in found[:AMBIGUOUS_MAX]]
            if len(found) > AMBIGUOUS_MAX:
                rows.append(f"(còn {len(found) - AMBIGUOUS_MAX} mục nữa chưa hiện)")
            raise _Stop(f'Có {len(found)} mục khớp "{raw}", chưa đổi gì. Hỏi chủ là mục nào rồi gọi lại bằng id:\n'
                        + "\n".join(rows))
        return found[0], key

    # ---- list (H3, G6) -------------------------------------------------

    def op_list(self, args):
        scope = _norm(args.get("scope") or "today")
        if scope not in SCOPES:
            raise _Stop(f'scope "{args.get("scope")}" không có. Các scope: {", ".join(SCOPES)}.')
        wanted = str(args.get("name") or args.get("title") or "").strip()
        query = _norm(wanted)
        pool = [t for t in self.tasks if query in _norm(t.get("title"))]
        note = f' (lọc theo tên "{wanted}")' if query else ""
        if scope == "all":
            rows = [(self.order(t), "- " + self.line(t)) for t in pool if _is_open(t)]
            head = f"Tất cả mục đang mở{note}"
        else:
            span = 0
            if scope == "upcoming":
                # `days` carries the day count here (contract); unreadable means the default.
                span = max(1, min(UPCOMING_MAX, _int(args.get("days"), UPCOMING_DEFAULT)))
            last = self.days_ahead(span + 1)[-1]
            rows = [row for row in (self.agenda(t, last, scope == "today") for t in pool) if row]
            head = (f"Hôm nay {self.today} ({_weekday_name(self.today)}){note}" if scope == "today" else
                    f"Sắp tới, từ {self.today} tới hết {last}{note}")
        if not rows:
            return f"OK: {head}: không có mục nào."
        rows.sort(key=lambda row: row[0])
        shown = rows if scope == "today" else rows[:LIST_CAP]  # today is never cut
        text = f"OK: {head}: {len(rows)} mục.\n" + "\n".join(row[1] for row in shown)
        if len(rows) > len(shown):
            text += f"\n(Đã cắt: còn {len(rows) - len(shown)} mục chưa hiện. Dùng name để lọc hẹp lại.)"
        return text

    def order(self, task):
        return (task.get("date") or "9999-99-99", task.get("time") or "99:99", str(task.get("title") or ""))

    def agenda(self, task, last, single_day):
        """(sort key, line) for an item that falls between today and `last`, else None."""
        rule = _rule(task)
        parts = [f'"{task.get("title") or ""}"', _kind_word(task)]
        if rule:
            table, skipped = task.get("done_dates"), task.get("skip_dates")
            span = (date.fromisoformat(last) - date.fromisoformat(self.today)).days + 1
            days = [d for d in self.days_ahead(span) if self.occurs(task, d) and not _marked(skipped, d)]
            if not days:
                return None
            first = days[0]
            if single_day:
                parts += self.detail(task)
                if not _is_appt(task):
                    parts.append("hôm nay đã tick" if _marked(table, first) else "hôm nay chưa tick")
            else:
                shown = [d + (" (đã tick)" if _marked(table, d) else "") for d in days[:OCCURRENCE_DATES]]
                more = f" và còn {len(days) - len(shown)} ngày nữa" if len(days) > len(shown) else ""
                parts.append("các ngày: " + ", ".join(shown) + more)
                parts += self.detail(task)
            parts.append(_rule_words(rule))
            if _habit_on(task):
                parts.append(self.streak_words(task))
        else:
            first = task.get("date") or ""
            if _is_appt(task):
                if not self.today <= first <= last:
                    return None  # a past appointment has gone by on its own
            elif task.get("status") == "done" or first > last:
                return None
            if not first:
                parts.append("chưa hẹn ngày")
            elif first < self.today:
                parts.append(f"QUÁ HẠN từ {first}")
            elif not single_day:
                parts.append(first)
            parts += self.detail(task)
        key = (first or "9999-99-99", task.get("time") or "99:99", str(task.get("title") or ""))
        return key, "- " + " | ".join(parts + self.tail(task))

    def streak_words(self, task):
        state = self.port.habit_state(task, self.today)
        state = state if isinstance(state, dict) else {}
        words = f'chuỗi {_int(state.get("streak"), 0)} ngày'
        return words + (", đang đóng băng" if state.get("frozen") else "")

    # ---- add (H1, H2, G4, G5) ------------------------------------------

    def op_add(self, args):
        title = " ".join(str(args.get("title") or args.get("name") or "").split())
        if not title:
            raise _Stop("Thêm thì cần tên (title). Hỏi chủ tên việc.")
        appt = self.kind(args.get("kind")) == "appt"
        day = self.optional(args.get("date"), self.day, "date")
        start = self.optional(args.get("time"), self.clock, "time")
        # Weekdays or a step without repeat add a plain task; the reply shows it does not repeat (H1).
        rule = self.rule_from(args, None)[1] if args.get("repeat") is not None else None
        habit = _flag(args.get("habit"))
        if habit and not rule:
            rule = {"unit": "day", "n": 1, "days": []}
        if appt and not (day and start):
            raise _Stop("Lịch hẹn cần đủ ngày (date) và giờ bắt đầu (time). Chưa thêm gì: hỏi chủ phần còn thiếu rồi gọi lại.")
        if rule and not day:
            day = self.today  # a repeating item needs an anchor day
        fields = {"title": title, "kind": "appt" if appt else "task", "from_naota": False}
        notes = []
        if day:
            fields["date"] = day
        if start:
            fields["time"] = start
            end = self.end_for(start, args.get("end"), args.get("duration"), APPT_DEFAULT_MINUTES if appt else 0)
            if end:
                fields["end"] = end
        if rule:
            fields["repeat"] = rule
        for key in ("notes", "location"):
            text = str(args.get(key) or "").strip()
            if text and not _wants_clear(text):
                fields[key] = text
        remind = self.remind(args.get("remind"))
        if appt:
            fields["remind"] = REMIND_DEFAULT if remind is None else remind
        elif remind is not None:
            fields["remind"] = remind
        if habit and not appt:  # an appointment repeats daily but carries no habit (G4)
            fields["habit"] = {"start": self.today, "remind": "auto"}
        if _flag(args.get("star")):
            if rule or appt:
                notes.append("Không gắn ưu tiên: sao chỉ dành cho việc một lần.")
            else:
                fields["star"] = True
        if args.get("tags") is not None and not _wants_clear(args["tags"]):
            ids, failed = self.tag_ids(args["tags"])
            if ids:
                fields["tags"] = ids
            if failed:
                notes.append("Không tạo được tag: " + ", ".join(failed) + ".")
        saved = self.must(self.port.add(self.brain, fields), "thêm").get("task") or fields
        return " ".join([f"OK: Đã thêm {self.line(saved)}.", WHERE_APPT if appt else WHERE_TASK] + notes)

    def optional(self, value, parse, field):
        text = str(value or "").strip()
        return parse(text, field) if text and not _wants_clear(text) else ""

    def kind(self, value):
        key = _norm(value)
        if not key:
            return None
        if key in ("appt", "appointment", "lich hen", "hen"):
            return "appt"
        if key in ("task", "viec"):
            return "task"
        raise _Stop(f'kind "{value}" không có. Chỉ có task (việc) và appt (lịch hẹn).')

    def remind(self, value):
        """Minutes before, kept as text; "0" means no reminder and is kept as given (G5)."""
        if value is None:
            return None
        minutes = _int(value, None)
        if minutes is None:
            words = re.findall(r"[a-z]+|\d+", _norm(value))
            numbers = [int(word) for word in words if word.isdigit()]
            refuses = _wants_clear(value) or (bool(words) and words[0] in _NO_FIRST)
            if refuses and not numbers:
                return "0"
            # "15 phút" is 15 and "1 tiếng" is 60; two numbers or a "half" would be a guess.
            if len(numbers) == 1 and not refuses and not {"ruoi", "nua"} & set(words) and "-" not in str(value):
                unit = (words + [""])[words.index(next(w for w in words if w.isdigit())) + 1]
                minutes = numbers[0] * _REMIND_UNITS.get(unit, 1)
        if minutes is None or minutes < 0:
            raise _Stop(f'remind phải là số phút nhắc trước ("0" là không nhắc), nhận được "{value}".')
        return str(minutes)

    # ---- update (H4, G8) -----------------------------------------------

    def op_update(self, args):
        task, selector = self.pick(args)
        given = {k for k in ("title", "date", "time", "end", "duration", "kind", "repeat", "every", "days", "habit",
                             "location", "remind", "notes", "tags", "star", "status") if args.get(k) not in (None, "")}
        if selector == "title":
            given.discard("title")  # used to find the item: not a new name
        blanks = [k for k in _BLANK_CLEARS if args.get(k) == ""
                  and (self.port.tags_of(task) if k == "tags" else task.get(k))]
        if not given and not blanks:
            raise _Stop("Sửa thì phải đưa ít nhất một trường cần đổi (title, date, time, repeat, tags...). Chưa đổi gì. "
                        'Muốn xoá một trường thì gửi chữ "none", ví dụ notes="none" hoặc date="none".')
        new, said = {}, []

        def now(key):
            return new[key] if key in new else task.get(key)

        def put(key, value, words):
            if (value or None) != (task.get(key) or None):
                new[key] = value
                said.append(words)
            else:
                new.pop(key, None)

        if "title" in given:
            title = " ".join(str(args["title"]).split())
            put("title", title, f'đổi tên thành "{title}"')
        for key, label in (("notes", "ghi chú"), ("location", "chỗ hẹn")):
            if key in given:
                text = "" if _wants_clear(args[key]) else str(args[key]).strip()
                put(key, text, f'{label}: "{text}"' if text else f"xoá {label}")
        for key, parse, label in (("date", self.day, "ngày"), ("time", self.clock, "giờ bắt đầu")):
            text = str(args.get(key) or "").strip()
            if text:
                value = "" if _wants_clear(text) else parse(text, key)
                put(key, value, f"{label} {value}" if value else f"xoá {label}")
        if "kind" in given:
            kind = self.kind(args["kind"])
            if (kind == "appt") != _is_appt(task):  # old data may lack kind, which means a plain task
                put("kind", kind, "đổi thành lịch hẹn" if kind == "appt" else "đổi thành việc")
        appt = now("kind") == "appt"
        changed, rule = self.rule_from(args, _rule(task))
        if changed:
            put("repeat", rule, _rule_words(rule) if rule else "thôi lặp")
        old_habit = _habit(task)
        if "habit" in given:
            if _flag(args["habit"]):
                if appt:
                    raise _Stop("Không bật thói quen trên lịch hẹn được. Chưa đổi gì. "
                                "Muốn có thói quen thì thêm một việc riêng (op=add habit=true).")
                if not rule:
                    rule = {"unit": "day", "n": 1, "days": []}
                    put("repeat", rule, "lặp hằng ngày")
                revived = {k: v for k, v in old_habit.items() if k != "off"} if old_habit else None
                put("habit", revived or {"start": self.today, "remind": "auto"}, "bật thói quen")
            elif old_habit and not old_habit.get("off"):
                put("habit", {**old_habit, "off": True}, "tắt thói quen (giữ cài đặt và chuỗi cũ để bật lại)")
        live_habit = now("habit") if isinstance(now("habit"), dict) else None
        if (appt or not rule) and live_habit and not live_habit.get("off"):
            put("habit", {**live_habit, "off": True}, "thôi thói quen")
        if "star" in given and _flag(args["star"]):
            if rule or appt:
                raise _Stop("Sao (ưu tiên) chỉ gắn được cho việc một lần, không gắn cho mục lặp hay lịch hẹn. Chưa đổi gì.")
            put("star", True, "gắn ưu tiên")
        elif now("star") and ("star" in given or rule or appt):
            put("star", False, "bỏ ưu tiên")
        if rule and not now("date"):
            put("date", self.today, f"lấy hôm nay {self.today} làm mốc lặp")
        if appt and not (now("date") and now("time")):
            raise _Stop("Lịch hẹn cần đủ ngày (date) và giờ bắt đầu (time). Chưa đổi gì: hỏi chủ phần còn thiếu rồi gọi lại.")
        self.settle_end(task, args, given, appt, now, put)
        if "remind" in given:
            minutes = self.remind(args["remind"])
            put("remind", minutes, f"nhắc trước {minutes} phút" if minutes != "0" else "không nhắc trước")
        if appt and "kind" in new and _int(now("remind"), -1) < 0:
            put("remind", REMIND_DEFAULT, f"nhắc trước {REMIND_DEFAULT} phút")
        want_done = None
        if "status" in given:
            status = _norm(args["status"])
            if status not in ("done", "open"):
                raise _Stop(f'status chỉ nhận done hoặc open, nhận được "{args["status"]}". Chưa đổi gì.')
            if rule or appt:
                raise _Stop("status chỉ dùng cho việc một lần. Việc lặp và thói quen thì tick theo ngày bằng "
                            "op=check hoặc op=uncheck kèm date; lịch hẹn không tick. Chưa đổi gì.")
            want_done = status == "done"
        notes = []
        if blanks:
            self.settle_blanks(task, args, given, blanks, new, said, notes, want_done)
        if "tags" in given:  # last, so a refused field above never leaves a new tag behind
            ids, failed = self.tag_ids("" if _wants_clear(args["tags"]) else args["tags"])
            if set(ids) != set(self.port.tags_of(task) or []):
                new["tags"] = ids
                names = {p.get("id"): str(p.get("name")) for p in self.tags}
                said.append("tag: " + (", ".join(names[i] for i in ids) or "không còn tag nào"))
            if failed:
                notes.append("Không tạo được tag: " + ", ".join(failed) + ".")
        if new:
            saved = self.must(self.port.edit(self.brain, task["id"], new), "sửa").get("task")
            task = saved or {k: v for k, v in {**task, **new}.items() if v is not None}
        if want_done is not None and (task.get("status") == "done") != want_done:
            result = self.port.tick(self.brain, task["id"], "", "naota", want_done)
            if not (isinstance(result, dict) and result.get("ok")):
                reason = str((result or {}).get("error") or "kho không nêu lý do") if isinstance(result, dict) else "kho không nêu lý do"
                saved_part = f'Đã lưu: {"; ".join(said)}. ' if said else ""
                raise _Stop(f"{saved_part}CHƯA đổi được trạng thái: {reason}")
            task = result.get("task") or {**task, "status": "done" if want_done else "open"}
            said.append("đánh dấu đã xong" if want_done else "mở lại")
        if not said:
            return " ".join([f"OK: Không có gì phải đổi, mục vốn đã như vậy: {self.line(task)}."] + notes)
        return " ".join([f'OK: Đã sửa ({"; ".join(said)}). Bây giờ: {self.line(task)}.'] + notes)

    def settle_blanks(self, task, args, given, blanks, new, said, notes, want_done):
        """Blank notes, location or tags clear only when the call asks for nothing else (G8)."""
        labels = ", ".join(_BLANK_CLEARS[key] for key in blanks)
        how = " hoặc ".join(f'{key}="none"' for key in blanks)
        # A value equal to the stored one is still a wish: a repeated call must not start erasing.
        # Fields left out here (kind, repeat, status, habit, star, every) are often padding when unchanged.
        wishes = any(key in given and not _wants_clear(args[key]) for key in
                     ("title", "date", "time", "end", "duration", "days", "remind", "notes", "location", "tags"))
        if wishes or new or (want_done is not None and (task.get("status") == "done") != want_done):
            notes.append(f"Giữ nguyên {labels} vì để rỗng là không đổi; chủ muốn xoá thì gửi {how}.")
        elif len(blanks) > 1 and self.padded:
            raise _Stop(f"Mọi trường đều để rỗng nên không rõ chủ muốn xoá gì: {labels}. Chưa đổi gì. "
                        f"Gọi lại với đúng trường cần xoá: {how}.")
        else:
            for key in blanks:
                new[key] = [] if key == "tags" else ""
                said.append(f"xoá {_BLANK_CLEARS[key]}")

    def settle_end(self, task, args, given, appt, now, put):
        """Keep the end consistent with the start: explicit end or minutes, else the old length (H4)."""
        start = now("time") or ""
        if not _is_time(start):
            if task.get("end") and "time" in given:
                put("end", "", "xoá giờ kết thúc")
            return
        kept = _span_minutes(task.get("time"), task.get("end"))
        default = APPT_DEFAULT_MINUTES if appt else 0
        if "end" in given or "duration" in given:
            cleared = "end" in given and _wants_clear(args["end"])
            end = self.end_for(start, args.get("end"), args.get("duration"), default if cleared else (kept or default))
        elif start != task.get("time"):
            end = _hhmm(_minutes(start) + (kept or default)) if (kept or default) else ""
        elif appt and not _span_minutes(start, now("end")):
            end = _hhmm(_minutes(start) + default)
        else:
            return
        put("end", end, f"giờ kết thúc {end}" if end else "xoá giờ kết thúc")

    # ---- delete, skip, check (H5 to H7, G9, G10) -----------------------

    def op_delete(self, args):
        task, _ = self.pick(args)
        line = self.line(task)
        self.must(self.port.remove(self.brain, task["id"]), "xoá")
        if not _rule(task):
            return f"OK: Đã xoá {line}."
        return (f"OK: Đã xoá {line}. Đây là mục lặp nên CẢ CHUỖI đã bị xoá, không chỉ một lần. "
                "Nếu chủ chỉ muốn bỏ một lần thì thêm lại mục này, rồi dùng op=skip kèm date của lần cần bỏ.")

    def op_skip(self, args):
        task, _ = self.pick(args)
        title = task.get("title") or ""
        if not _rule(task):
            raise _Stop(f'"{title}" là {_kind_word(task)} một lần, không có lần lặp nào để bỏ qua. '
                        "Muốn dời thì op=update kèm date mới; muốn bỏ hẳn thì op=delete.")
        skipped, done = task.get("skip_dates"), task.get("done_dates")
        day = self.optional(args.get("date"), self.day, "date")
        if day:
            if not self.occurs(task, day):
                raise _Stop(f'Ngày {day} không có trong lịch của "{title}" ({_rule_words(_rule(task))}). Chưa đổi gì.')
            if _marked(skipped, day):
                return f'OK: Lần {day} của "{title}" vốn đã được bỏ qua, không đổi gì thêm.'
        else:
            # Day by day so the port's own rule decides; the window reaches yearly items (G9).
            day = next((d for d in self.days_ahead(SCAN_DAYS)
                        if self.occurs(task, d) and not _marked(skipped, d) and not _marked(done, d)), None)
            if not day:
                raise _Stop(f'Không tìm thấy lần sắp tới nào chưa tick của "{title}". Đưa date cụ thể.')
        table = dict(skipped) if isinstance(skipped, dict) else {d: 1 for d in (skipped or ())}
        table[day] = 1  # earlier skips stay
        self.must(self.port.edit(self.brain, task["id"], {"skip_dates": table}), "bỏ qua")
        return (f'OK: Đã bỏ qua lần {day} ({_weekday_name(day)}) của "{title}". Lần này tính là đã xử lý, '
                "không tính vào chuỗi giữ lửa. Lịch lặp giữ nguyên, các lần khác không đổi.")

    def op_check(self, args):
        return self.tick(args, True)

    def op_uncheck(self, args):
        return self.tick(args, False)

    def tick(self, args, done):
        task, _ = self.pick(args)
        title = task.get("title") or ""
        if _is_appt(task):
            raise _Stop(f'"{title}" là lịch hẹn, không tick được: lịch hẹn tự qua khi hết giờ. '
                        "Muốn bỏ một buổi của lịch lặp thì op=skip; muốn dời thì op=update.")
        if not _rule(task):
            if (task.get("status") == "done") == done:
                return f'OK: "{title}" vốn {"đã xong" if done else "đang mở"}, không đổi gì.'
            self.must(self.port.tick(self.brain, task["id"], "", "naota", done), "tick" if done else "bỏ tick")
            return (f'OK: Đã tick xong việc "{title}" (Naota tick theo lời chủ, chủ bỏ tick được trên trang).'
                    if done else f'OK: Đã mở lại việc "{title}".')
        day = self.optional(args.get("date"), self.day, "date") or self.today
        if _marked(task.get("done_dates"), day) == done:
            return f'OK: "{title}" ngày {day} vốn {"đã tick" if done else "chưa tick"}, không đổi gì.'
        result = self.must(self.port.tick(self.brain, task["id"], day, "naota", done), "tick" if done else "bỏ tick")
        after = result.get("task") or task
        if done:
            text = f'OK: Đã tick "{title}" ngày {day}. Đây là Naota tick theo lời chủ, chủ bỏ tick được trên trang.'
            if not self.occurs(task, day):  # the owner made up for another day (H7)
                text += f" Ngày này không có trong lịch ({_rule_words(_rule(task))}) nên không cộng vào chuỗi."
            elif _marked(task.get("skip_dates"), day):
                text += " Lần này trước đó đã được bỏ qua, nay ghi là đã làm."
        else:
            text = f'OK: Đã bỏ tick "{title}" ngày {day}.'
        if _habit_on(after):
            text += f" Thói quen này bây giờ: {self.streak_words(after)} (tính tới hôm nay {self.today})."
        return text


def _dispatch(args, ctx):
    args = args if isinstance(args, dict) else {}
    op = str(args.get("op") or "").strip().lower()
    if op not in OPS:  # first gate (G3); a call with no arguments lands here too
        raise _Stop(f'op "{args.get("op") or ""}" không có. Các op: {", ".join(OPS)}.')
    if op != "list" and _turn_kind(ctx) == "other":  # second gate, before any store access
        return REFUSAL
    args, padded = _clean(op, args)
    brain = getattr(ctx, "vault_root", None)
    if not str(brain or "").strip():
        # Never fall back to a default brain: that would write into someone else's list.
        raise _Stop("Không biết lượt này thuộc bộ não nào nên không mở danh sách. Chưa đổi gì.")
    port = _wired["port"]
    live = port.live() if port is not None else None
    ready, tz = live if live else (False, None)
    if not ready:
        raise _Stop("Kho việc chưa sẵn sàng (máy vừa bật). Chưa đổi gì; thử lại sau ít phút.")
    return getattr(_Run(port, brain, _today(tz), padded), "op_" + op)(args)


async def handle(args, ctx):
    """Tool handler: always returns text starting with OK:, ERROR: or REFUSED:."""
    try:
        return _dispatch(args, ctx)
    except _Stop as stop:
        return f"ERROR: {stop}"
    except Exception as error:  # nothing may escape to the chat loop
        return (f"ERROR: naota_mytask gặp sự cố ({type(error).__name__}: {error}). "
                "Không chắc đã đổi gì: gọi op=list để kiểm trước khi nói với chủ.")


def register(ctx):
    port, turn = getattr(ctx, "mytask_port", None), getattr(ctx, "mytask_turn", None)
    if port is not None or turn is not None:
        wire(port or _wired["port"], turn or _wired["turn"], _wired["clock"])
    ctx.register_tool(TOOL, DESCRIPTION, handle, schema=SCHEMA, min_mode="readonly",
                      op_modes=dict(OP_MODES), emoji="✅")
