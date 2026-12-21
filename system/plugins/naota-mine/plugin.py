"""Bundled plugin: tool `naota_mytask`, the owner's own tasks, appointments and habits, from chat on any engine.

It is the chat side of the "Mine" tab on the Tasks page (server/my_tasks.py; spec
docs/dev/2026-10-nhiem-vu-spec.md sections 7, 8.4 and 11). The rule behind it: whatever the owner can change on
that page can also be asked for in chat. Like naota-task it works in-process, no HTTP route is opened for it.

Operations:

    add      a one-off task, a repeat, a habit or an appointment (kind=appt with date, time, end or duration,
             place and reminder)
    list     today (default), the coming days (scope=upcoming) or everything (scope=all), optionally by name
    update   any one field of one item: title, date, time, end, kind (task <-> appt), repeat, place, reminder,
             notes, tags, habit on/off, star, done/open
    delete   one item (a repeat goes as a whole)
    skip     one time of a repeat (counted as handled, never as done)
    check / uncheck   tick or untick a one-off, or one day of a repeat or habit

Ticking is where it can go wrong: one wrong tick and the owner stops trusting the streak. So an op on one item
acts only when exactly ONE item matches; several matches go back as a list for the model to ask about, and every
tick made here is stored with by="naota" so the page can flag it and the owner can undo it.

What this file returns is read by the model, not shown on a screen, so it stays in Vietnamese like the other tool
results.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

import my_tasks as my_tasks_mod

WD = {
    "cn": 0,
    "chu nhat": 0,
    "t2": 1,
    "thu 2": 1,
    "thu hai": 1,
    "t3": 2,
    "thu 3": 2,
    "thu ba": 2,
    "t4": 3,
    "thu 4": 3,
    "thu tu": 3,
    "t5": 4,
    "thu 5": 4,
    "thu nam": 4,
    "t6": 5,
    "thu 6": 5,
    "thu sau": 5,
    "t7": 6,
    "thu 7": 6,
    "thu bay": 6,
    "sun": 0,
    "mon": 1,
    "tue": 2,
    "wed": 3,
    "thu": 4,
    "fri": 5,
    "sat": 6,
}
WD_NAME = ["CN", "T2", "T3", "T4", "T5", "T6", "T7"]
NONE_WORDS = ("", "none", "khong", "null", "bo", "xoa")
TAG_COLOR = "#3b82f6"

_UNITS = ("day", "week", "month", "year")
_UNIT_WORD = {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}
_LAST_MINUTE = 23 * 60 + 59
_NO_BRAIN = "ERROR: chưa xác định brain hiện tại."
_NO_DATE = "chưa hẹn ngày"


def _norm(s: str) -> str:
    """Lower case, đ to d, accents dropped, runs of whitespace folded to one space."""
    decomposed = unicodedata.normalize("NFD", str(s or "").lower().replace("đ", "d"))
    bare = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", bare).strip()


def _store():
    f = my_tasks_mod.current()
    if f is None:
        return None, (
            "ERROR: kho việc của tôi chưa sẵn sàng (máy chủ đang khởi động?). Thử lại sau vài giây."
        )
    return f, ""


def _today(f) -> str:
    zone = f.deps.tz() if f.deps.tz else None
    return datetime.now(zone).date().isoformat()


def _has(args, key) -> bool:
    return key in args and args.get(key) is not None


def _week_days(raw) -> list:
    picked = set()
    for part in re.split(r"[,;/]+", str(raw or "")):
        key = _norm(part)
        if key in WD:
            picked.add(WD[key])
    return sorted(picked)


def _repeat(args) -> dict | None:
    unit = _norm(args.get("repeat"))
    if unit in NONE_WORDS or unit not in _UNITS:
        return None
    try:
        every = max(1, int(args.get("every") or 1))
    except (TypeError, ValueError):
        every = 1
    rule = {"unit": unit, "n": every}
    if unit == "week":
        rule["days"] = _week_days(args.get("days"))
    return rule


def _rep_text(rep: dict | None) -> str:
    if not rep:
        return "không lặp"
    every, unit = rep.get("n") or 1, rep.get("unit")
    word = _UNIT_WORD.get(unit, unit)
    text = f"mỗi {word}" if every == 1 else f"mỗi {every} {word}"
    if unit == "week" and rep.get("days"):
        text += " (" + ", ".join(WD_NAME[d] for d in rep["days"]) + ")"
    return text


def _minutes(hm: str) -> int:
    return int(hm[:2]) * 60 + int(hm[3:5])


def _hm(m: int) -> str:
    clamped = min(_LAST_MINUTE, max(0, m))
    hours, mins = divmod(clamped, 60)
    return f"{hours:02d}:{mins:02d}"


def _date_arg(v):
    """A date argument: YYYY-MM-DD, or a word that clears it (None). Anything else raises ValueError."""
    text = str(v or "").strip()
    if _norm(text) in NONE_WORDS:
        return None
    if not my_tasks_mod._clean_date(text):
        raise ValueError(f"ngày '{text}' không đúng dạng YYYY-MM-DD")
    return text


def _time_arg(v) -> str:
    text = str(v or "").strip()
    if _norm(text) in NONE_WORDS:
        return ""
    if len(text) == 4 and text[1] == ":":
        text = "0" + text
    if not my_tasks_mod._clean_time(text):
        raise ValueError(f"giờ '{text}' không đúng dạng HH:MM")
    return text


def _tag_ids(f, brain: str, names) -> list:
    """Tag names to this brain's tag ids; a name with no tag yet gets one created."""
    data = f.load(brain)
    known = {_norm(p.get("name")): p["id"] for p in data.get("projects", []) if p.get("id")}
    pieces = re.split(r"[,;]+", names) if isinstance(names, str) else (names or [])
    ids = []
    for raw in pieces:
        name = str(raw or "").strip()
        if not name:
            continue
        tag_id = known.get(_norm(name))
        if not tag_id:
            made = f.project(brain, {"name": name, "color": TAG_COLOR})
            if not made.get("ok"):
                continue
            tag_id = made["project"]["id"]
            known[_norm(name)] = tag_id
        if tag_id not in ids:
            ids.append(tag_id)
    return ids


def _tag_names(data: dict, t: dict) -> list:
    by_id = {p.get("id"): p.get("name") for p in data.get("projects", [])}
    return [by_id[x] for x in my_tasks_mod.task_tags(t) if by_id.get(x)]


def _live_habit(t: dict) -> bool:
    return bool(t.get("habit")) and not (t["habit"] or {}).get("off")


def _kind(t: dict) -> str:
    if t.get("kind") == "appt":
        return "lịch hẹn"
    if _live_habit(t):
        return "thói quen"
    return "việc lặp" if t.get("repeat") else "việc"


def _still_open(t: dict) -> bool:
    return bool(t.get("repeat")) or t.get("kind") == "appt" or t.get("status") != "done"


def _describe(t: dict, data: dict) -> str:
    when = t.get("date") or _NO_DATE
    if t.get("time"):
        when += " " + t["time"] + ("-" + t["end"] if t.get("end") else "")
    parts = [_kind(t), when]
    if t.get("repeat"):
        parts.append(_rep_text(t["repeat"]))
    if t.get("location"):
        parts.append("tại " + t["location"])
    if t.get("kind") == "appt" and str(t.get("remind") or "0") not in ("", "0"):
        parts.append(f"nhắc trước {t['remind']} phút")
    tags = _tag_names(data, t)
    if tags:
        parts.append("tag " + ", ".join(tags))
    if t.get("star"):
        parts.append("ưu tiên")
    if not t.get("repeat") and t.get("status") == "done":
        parts.append("ĐÃ XONG")
    return f"\"{t.get('title')}\" ({'; '.join(parts)}) id={t.get('id')}"


def _matches(tasks, args):
    """Candidate items for the id or name in args; a str instead when neither was given usefully."""
    wanted_id = str(args.get("id") or "").strip()
    if wanted_id:
        return [t for t in tasks if t.get("id") == wanted_id]
    query = _norm(args.get("name") or "")
    if len(query) < 2:
        return "ERROR: cần id hoặc name (tên việc / lịch hẹn)."
    exact = [t for t in tasks if _norm(t.get("title")) == query]
    found = exact or [
        t for t in tasks if query in _norm(t.get("title")) or _norm(t.get("title")) in query
    ]
    return [t for t in found if _still_open(t)] or found


def _pick(args, tasks):
    """One item, by id or by name: (task, None), or (None, text for the model)."""
    hits = _matches(tasks, args)
    if isinstance(hits, str):
        return None, hits
    if not hits:
        return None, (
            "Không thấy việc nào khớp. Hỏi lại người dùng tên chính xác, hoặc gọi op=list scope=all "
            "để xem."
        )
    if len(hits) > 1:
        listed = "\n".join(
            f"- {t['title']} ({_kind(t)}, {t.get('date') or _NO_DATE}) id={t['id']}"
            for t in hits[:10]
        )
        return None, (
            "Có nhiều mục khớp, HỎI LẠI người dùng là mục nào (hoặc dùng id), đừng đoán:\n" + listed
        )
    return hits[0], None


def _open_store(ctx, no_brain=_NO_BRAIN):
    """(store, error text). Every op starts with the same two checks."""
    if not ctx.vault_root:
        return None, no_brain
    return _store()


def _open_item(args, ctx):
    """(store, data, item, error text) for the ops that work on one item."""
    f, err = _open_store(ctx)
    if err:
        return None, None, None, err
    data = f.load(ctx.vault_root)
    item, msg = _pick(args, data.get("tasks", []))
    if not item:
        return f, data, None, msg
    return f, data, item, ""


def _appt_fields(args, start, end) -> dict:
    length = int(args.get("duration") or 60)
    finish = end if end and end > start else _hm(_minutes(start) + max(5, length))
    remind = args.get("remind") if _has(args, "remind") else "15"
    return {
        "kind": "appt",
        "end": finish,
        "location": str(args.get("location") or ""),
        "remind": str(remind),
    }


def _them(args, ctx) -> str:
    f, err = _open_store(ctx, "ERROR: chưa xác định brain hiện tại, không thêm được việc.")
    if err:
        return err
    title = str(args.get("title") or "").strip()
    if not title:
        return "ERROR: thiếu title (tên việc)."
    rep = _repeat(args)
    habit = bool(args.get("habit"))
    appt = str(args.get("kind") or "") == "appt"
    today = _today(f)
    try:
        day = _date_arg(args.get("date")) if _has(args, "date") else None
        start = _time_arg(args.get("time")) if _has(args, "time") else ""
        end = _time_arg(args.get("end")) if _has(args, "end") else ""
    except ValueError as e:
        return f"ERROR: {e}."
    needs_today = habit or (rep and not day)
    payload = {
        "title": title,
        "date": day or (today if needs_today else None),
        "time": start,
        "repeat": rep,
        "notes": args.get("notes") or "",
        "from_naota": False,
    }
    if appt:
        if not payload["date"] or not start:
            return (
                "ERROR: lịch hẹn cần date (YYYY-MM-DD) và time (HH:MM). Hỏi lại người dùng giờ hẹn."
            )
        payload.update(_appt_fields(args, start, end))
    if habit and rep is None:
        payload["repeat"] = {"unit": "day", "n": 1}
    if habit and not appt:
        payload["habit"] = {"start": today, "remind": "auto"}
    if _has(args, "tags"):
        payload["tags"] = _tag_ids(f, ctx.vault_root, args.get("tags"))
    if args.get("star") and not payload["repeat"] and not appt:
        payload["star"] = True
    made = f.create(ctx.vault_root, payload)
    if not made.get("ok"):
        return "ERROR: " + str(made.get("error") or "không thêm được")
    shown = _describe(made["task"], f.load(ctx.vault_root))
    return "OK: đã thêm " + shown + " vào tab Việc của tôi, trang Nhiệm vụ."


def _occurs_between(t: dict, a: str, b: str) -> list:
    """Dates in [a, b] that a repeat lands on, skipped times left out (at most 40)."""
    anchor = t.get("date") or (t.get("habit") or {}).get("start") or a
    skipped = t.get("skip_dates") or {}
    day, last = date.fromisoformat(a), date.fromisoformat(b)
    found = []
    while day <= last and len(found) < 40:
        iso = day.isoformat()
        if my_tasks_mod.occurs_on(t["repeat"], anchor, iso) and iso not in skipped:
            found.append(iso)
        day += timedelta(days=1)
    return found


def _repeat_line(t, today, end, scope):
    hits = _occurs_between(t, today, end)
    if not hits:
        return None
    ticked = today in (t.get("done_dates") or {}) and hits[0] == today
    streak = ""
    if _live_habit(t):
        state = my_tasks_mod.habit_state(t, today)
        streak = f", thói quen chuỗi {state['cur']} ngày"
        if state["frozen"]:
            streak += ", ĐANG ĐÓNG BĂNG"
    when = ", ".join(hits[:7]) if scope == "upcoming" else (t.get("time") or "")
    when_part = ", " + when if when else ""
    return (
        f"- [{'x' if ticked else ' '}] {t['title']} ({_kind(t)} {_rep_text(t['repeat'])}"
        f"{when_part}{streak}) id={t['id']}"
    )


def _appt_line(t, today, end):
    if not (t.get("date") and today <= t["date"] <= end):
        return None
    place = ", " + t["location"] if t.get("location") else ""
    return (
        f"- {t['title']} (lịch hẹn {t['date']} {t.get('time', '')}-{t.get('end', '')}{place}) "
        f"id={t['id']}"
    )


def _task_line(t, today, end, scope):
    if t.get("status") == "done":
        return None
    limit = end if scope == "upcoming" else today
    if not (t.get("date") or "") <= limit:
        return None
    late = " QUÁ HẠN" if t.get("date") and t["date"] < today else ""
    clock = " " + t["time"] if t.get("time") else ""
    star = ", ưu tiên" if t.get("star") else ""
    return f"- [ ] {t['title']} ({t.get('date') or _NO_DATE}{clock}{late}{star}) id={t['id']}"


def _liet_ke(args, ctx) -> str:
    f, err = _open_store(ctx)
    if err:
        return err
    today = _today(f)
    data = f.load(ctx.vault_root)
    scope = _norm(args.get("scope") or "today")
    query = _norm(args.get("name") or args.get("query") or "")
    tasks = [t for t in data.get("tasks", []) if not query or query in _norm(t.get("title"))]
    if scope == "all":
        rows = ["- " + _describe(t, data) for t in tasks if _still_open(t)]
        body = "\n".join(rows) if rows else "(không có)"
        return f"Tất cả việc, lịch hẹn và thói quen đang mở ({len(rows)}):\n" + body
    try:
        span = max(1, min(60, int(args.get("days") or 7)))
    except (TypeError, ValueError):
        span = 7
    if scope == "upcoming":
        end = (date.fromisoformat(today) + timedelta(days=span)).isoformat()
    else:
        end = today
    rows = []
    for t in tasks:
        if t.get("repeat"):
            row = _repeat_line(t, today, end, scope)
        elif t.get("kind") == "appt":
            row = _appt_line(t, today, end)
        else:
            row = _task_line(t, today, end, scope)
        if row is not None:
            rows.append(row)
    if scope == "upcoming":
        head = f"Việc và lịch hẹn từ {today} đến {end}"
    else:
        head = "Việc của người dùng hôm nay " + today
    return head + ":\n" + ("\n".join(rows) if rows else "(không có)")


def _repeat_change(args, t, patch, changed, today):
    """Fill the repeat part of an update; returns an error text or ""."""
    if _has(args, "repeat"):
        patch["repeat"] = _repeat(args)
        changed.append("lặp")
        if patch["repeat"] and not (patch.get("date") or t.get("date")):
            patch["date"] = today
        if not patch["repeat"] and t.get("habit"):
            patch["habit"] = None
        return ""
    if not (_has(args, "every") or _has(args, "days")):
        return ""
    current = dict(t.get("repeat") or {})
    if not current:
        return "ERROR: mục này không lặp; truyền repeat (day|week|month|year) để bật lặp."
    if _has(args, "days"):
        days = args.get("days")
    else:
        days = ",".join(WD_NAME[d] for d in current.get("days") or [])
    every = args.get("every") or current.get("n")
    patch["repeat"] = _repeat({"repeat": current["unit"], "every": every, "days": days})
    changed.append("lặp")
    return ""


def _appt_change(args, t, patch, kind):
    """Keep an appointment consistent after an update; returns an error text or ""."""
    day = patch.get("date", t.get("date"))
    start = patch.get("time", t.get("time"))
    if not day or not start:
        return (
            "ERROR: lịch hẹn cần ngày và giờ bắt đầu. Hỏi lại người dùng giờ hẹn rồi gọi lại với date "
            "và time."
        )
    end = patch.get("end", t.get("end")) or ""
    length = int(args.get("duration") or 0)
    if length:
        patch["end"] = _hm(_minutes(start) + max(5, length))
    elif not end or end <= start:
        had_span = t.get("end") and t.get("time") and t["end"] > t["time"]
        old_length = (_minutes(t["end"]) - _minutes(t["time"])) if had_span else 60
        patch["end"] = _hm(_minutes(start) + max(5, old_length))
    if kind == "appt" and not str(t.get("remind") or "").isdigit() and "remind" not in patch:
        patch["remind"] = "15"
    if t.get("habit"):
        patch["habit"] = None  # an appointment is never a habit
    if t.get("star"):
        patch["star"] = False  # the priority star is for one-off tasks
    return ""


def _habit_change(args, t, patch, final_kind, today) -> str:
    if args.get("habit"):
        if final_kind == "appt":
            return "ERROR: lịch hẹn không bật thói quen được; đổi kind=task trước."
        if not patch.get("repeat", t.get("repeat")):
            patch["repeat"] = {"unit": "day", "n": 1}
            patch.setdefault("date", t.get("date") or today)
        habit = dict(t.get("habit") or {})
        habit.pop("off", None)
        patch["habit"] = habit or {"start": today, "remind": "auto"}
    elif t.get("habit"):
        patch["habit"] = dict(t["habit"], off=True)
    return ""


def _sua(args, ctx) -> str:
    """Change any field of one item; only the keys that were passed change."""
    f, _data, t, err = _open_item(args, ctx)
    if err:
        return err
    today = _today(f)
    patch, changed = {"id": t["id"]}, []
    try:
        if _has(args, "title") and str(args["title"]).strip():
            patch["title"] = str(args["title"]).strip()
            changed.append("tên")
        for key, label, parse in (
            ("date", "ngày", _date_arg),
            ("time", "giờ", _time_arg),
            ("end", "giờ kết thúc", _time_arg),
        ):
            if _has(args, key):
                patch[key] = parse(args[key])
                changed.append(label)
    except ValueError as e:
        return f"ERROR: {e}."
    problem = _repeat_change(args, t, patch, changed, today)
    if problem:
        return problem
    for key, label in (("location", "địa điểm"), ("notes", "ghi chú")):
        if _has(args, key):
            patch[key] = str(args[key] or "")
            changed.append(label)
    if _has(args, "remind"):
        patch["remind"] = str(args["remind"] or "0")
        changed.append("nhắc trước")
    if _has(args, "tags"):
        patch["tags"] = _tag_ids(f, ctx.vault_root, args["tags"])
        changed.append("tag")
    kind = str(args.get("kind") or "")
    if kind in ("task", "appt") and kind != (t.get("kind") or "task"):
        patch["kind"] = kind
        changed.append("loại (" + ("lịch hẹn" if kind == "appt" else "việc") + ")")
    final_kind = patch.get("kind") or t.get("kind") or "task"
    if final_kind == "appt":
        problem = _appt_change(args, t, patch, kind)
        if problem:
            return problem
    if _has(args, "habit"):
        problem = _habit_change(args, t, patch, final_kind, today)
        if problem:
            return problem
        changed.append("thói quen")
    if _has(args, "star"):
        repeats = patch.get("repeat", t.get("repeat"))
        if args.get("star") and (repeats or final_kind == "appt"):
            return (
                "ERROR: chỉ việc một lần mới gắn sao ưu tiên được (việc lặp, thói quen và lịch hẹn "
                "thì không)."
            )
        patch["star"] = bool(args.get("star"))
        changed.append("ưu tiên")
    status = str(args.get("status") or "")
    flips = status in ("done", "open")
    if len(patch) == 1 and not flips:
        return (
            "ERROR: không có gì để sửa. Truyền trường cần đổi (title, date, time, end, kind, repeat, "
            "location, remind, notes, tags, habit, star, status)."
        )
    saved = f.update(ctx.vault_root, patch) if len(patch) > 1 else {"ok": True, "task": t}
    if not saved.get("ok"):
        return "ERROR: " + str(saved.get("error") or "không sửa được")
    if flips:
        if t.get("repeat"):
            return "ERROR: việc lặp thì dùng op=check / uncheck với date, hoặc op=skip để bỏ qua một lần."
        saved = f.check(ctx.vault_root, t["id"], "", "naota", status == "done")
        changed.append("đã xong" if status == "done" else "mở lại")
    now = _describe(saved["task"], f.load(ctx.vault_root))
    return "OK: đã sửa " + ", ".join(changed) + ". Bây giờ: " + now


def _xoa(args, ctx) -> str:
    f, data, t, err = _open_item(args, ctx)
    if err:
        return err
    shown = _describe(t, data)
    gone = f.delete(ctx.vault_root, t["id"])
    if not gone.get("ok"):
        return "ERROR: " + str(gone.get("error") or "không xoá được")
    whole = " (cả chuỗi lặp; muốn bỏ một lần thôi thì dùng op=skip)" if t.get("repeat") else ""
    return f"OK: đã xoá {shown}{whole}."


def _next_open_time(t, today):
    horizon = (date.fromisoformat(today) + timedelta(days=400)).isoformat()
    ticked = t.get("done_dates") or {}
    upcoming = [d for d in _occurs_between(t, today, horizon) if d not in ticked]
    return upcoming[0] if upcoming else None


def _bo_qua(args, ctx) -> str:
    """Skip one time of a repeat: the date given, or else its next time from today."""
    f, _data, t, err = _open_item(args, ctx)
    if err:
        return err
    if not t.get("repeat"):
        return (
            "ERROR: chỉ việc lặp hoặc lịch hẹn lặp mới bỏ qua một lần được. Việc một lần thì dời ngày "
            "(op=update date) hoặc xoá."
        )
    today = _today(f)
    try:
        day = _date_arg(args.get("date")) if _has(args, "date") else None
    except ValueError as e:
        return f"ERROR: {e}."
    if not day:
        day = _next_open_time(t, today)
    anchor = t.get("date") or (t.get("habit") or {}).get("start") or today
    if not day or not my_tasks_mod.occurs_on(t["repeat"], anchor, day):
        return (
            f"ERROR: \"{t['title']}\" không có lần nào vào ngày "
            f"{day or '(không tìm thấy lần tới)'}."
        )
    skipped = dict(t.get("skip_dates") or {})
    skipped[day] = 1
    saved = f.update(ctx.vault_root, {"id": t["id"], "skip_dates": skipped})
    if not saved.get("ok"):
        return "ERROR: " + str(saved.get("error") or "không bỏ qua được")
    return (
        f"OK: đã bỏ qua \"{t['title']}\" ngày {day} (tính là đã xử lý, không tính lửa). "
        "Lịch lặp giữ nguyên."
    )


def _tich(args, ctx, done: bool = True) -> str:
    f, err = _open_store(ctx)
    if err:
        return err
    today = _today(f)
    data = f.load(ctx.vault_root)
    t, msg = _pick(args, data.get("tasks", []))
    if not t:
        return msg
    if t.get("kind") == "appt":
        return "ERROR: lịch hẹn không cần tích, nó tự qua khi hết giờ."
    day = str(args.get("date") or "") or today
    repeats = bool(t.get("repeat"))
    saved = f.check(ctx.vault_root, t["id"], day if repeats else "", "naota", done)
    if not saved.get("ok"):
        return "ERROR: " + str(saved.get("error") or "không tích được")
    if not done:
        return f"OK: đã bỏ tích \"{t['title']}\"" + (f" ngày {day}." if repeats else ".")
    if t.get("habit") and repeats:
        state = my_tasks_mod.habit_state(saved["task"], today)
        return (
            f"OK: đã tích \"{t['title']}\" ngày {day} (Naota tích theo lời người dùng, họ bỏ tích "
            f"được trên trang Nhiệm vụ). Chuỗi giữ lửa: {state['cur']} ngày."
        )
    return f"OK: đã đánh dấu xong \"{t['title']}\"."


_ABOUT = (
    "Việc, lịch hẹn và thói quen của CHÍNH người dùng (tab Việc của tôi trên trang Nhiệm vụ). Thứ gì "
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


def _params() -> dict:
    def plain(kind="string"):
        return {"type": kind}

    props = {
        "op": {
            "type": "string",
            "enum": ["add", "list", "update", "delete", "skip", "check", "uncheck"],
        }
    }
    for key in ("id", "name", "title", "date", "time", "end"):
        props[key] = plain()
    props["duration"] = plain("integer")
    props["kind"] = {"type": "string", "enum": ["task", "appt"]}
    props["repeat"] = {"type": "string", "enum": ["none", *_UNITS]}
    props["every"] = plain("integer")
    props["days"] = plain()
    props["habit"] = plain("boolean")
    for key in ("location", "remind", "notes", "tags"):
        props[key] = plain()
    props["star"] = plain("boolean")
    props["status"] = {"type": "string", "enum": ["done", "open"]}
    props["scope"] = {"type": "string", "enum": ["today", "upcoming", "all"]}
    return {"type": "object", "properties": props, "required": ["op"]}


def register(ctx):
    ctx.register_tool(
        "naota_mytask",
        _ABOUT,
        _chay,
        schema=_params(),
        # A read-only run (a reminder at `suggest`) may list the owner's tasks; every op that
        # changes them needs `safe`, and an op missing from this map falls back to the strongest level.
        min_mode="readonly",
        op_modes={
            "list": "readonly",
            "add": "safe",
            "update": "safe",
            "delete": "safe",
            "skip": "safe",
            "check": "safe",
            "uncheck": "safe",
        },
        emoji="✅",
    )


# Telling is not assigning: an assignment makes a task, a notice does not. A webhook (a new POS order), a customer
# bot (a new Messenger customer) or a background job used to tell the owner about an event by adding it to the Mine
# tab, which then filled up with dozens of "Xử lý đơn mới..." items. The Mine tab holds only what the owner hands
# out, so every op that changes it runs on the owner's own live turn and nowhere else.
WRITE_OPS = ("add", "update", "delete", "skip", "check", "uncheck")
NOT_OWNER = (
    "REFUSED: the Mine tab holds only the owner's own tasks, added when the owner asks in a live chat. This "
    "run is not that (a background job, a reminder, a webhook event or a customer chatbot), so nothing was "
    "changed. To tell the owner about an event (a new order, a new customer), write it in your final answer: "
    "it reaches the owner's notifications by itself. Work for Naota to do goes to naota_task."
)


def owner_turn_refusal() -> str:
    """ "" when the running turn may change the owner's list, otherwise the refusal for the model.

    The owner's own surfaces (dashboard, the owner's channels) carry `la_chu` and a background job carries `job`;
    a customer bot, a team step and every background run are not the owner. No turn at all means the owner's chat
    on an engine that cannot carry the turn yet (Grok Build, Antigravity), so that passes: webhook runs bind a
    turn of their own (`reminders._run_task`) exactly so they are not taken for it."""
    try:
        import turn_context

        turn = turn_context.current()
    except Exception:  # outside the server (the plugin tested on its own)
        return ""
    if turn is None or (turn.get("la_chu") and not turn.get("job")):
        return ""
    return NOT_OWNER


_HANDLERS = {
    "add": _them,
    "list": _liet_ke,
    "update": _sua,
    "delete": _xoa,
    "skip": _bo_qua,
}


async def _chay(args, ctx) -> str:
    args = args or {}
    op = str(args.get("op") or "").strip().lower()
    if op in WRITE_OPS:
        refused = owner_turn_refusal()
        if refused:
            return refused
    handler = _HANDLERS.get(op)
    if handler is not None:
        return handler(args, ctx)
    if op in ("check", "uncheck"):
        return _tich(args, ctx, op == "check")
    return "ERROR: op phải là add, list, update, delete, skip, check hoặc uncheck."
