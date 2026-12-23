"""Tests for naota_mytask. Run: python tests/run.py mytask_tool. Fake store port (11 operations) and a fake clock."""
import asyncio, copy, inspect, re, sys, time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from _paths import ROOT  # noqa: E402

FOLDER = ROOT / "system" / "plugins" / "naota-mine"
sys.path.insert(0, str(FOLDER))
import plugin  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

VN = timezone(timedelta(hours=7))
NOW = [datetime(2026, 12, 22, 23, 30, tzinfo=timezone.utc)]  # 06:30 on Wednesday 2026-12-23 in Vietnam
TODAY = "2026-12-23"

class FakePort:
    def __init__(self, tasks=(), tags=(), tz=VN, ready=True):
        self.tasks, self.tags = [dict(t) for t in tasks], [dict(p) for p in tags]
        self.tz, self.ready, self.writes, self.deny, self.brains, self.seq = tz, ready, [], {}, [], 0
    def live(self):
        return (self.ready, self.tz)
    def load(self, brain):
        self.brains.append(brain)
        return {"tasks": copy.deepcopy(self.tasks), "projects": copy.deepcopy(self.tags)}
    def _write(self, op, *detail):
        if op in self.deny:
            return {"ok": False, "error": self.deny[op]}
        self.writes.append((op,) + detail)
        return None
    def get(self, task_id):
        return next(t for t in self.tasks if t["id"] == task_id)
    def add(self, brain, fields):
        if refused := self._write("add", fields):
            return refused
        self.seq += 1
        self.tasks.append({"id": f"n{self.seq}", **copy.deepcopy(fields)})
        return {"ok": True, "task": copy.deepcopy(self.tasks[-1])}
    def edit(self, brain, task_id, changes):
        if refused := self._write("edit", task_id, changes):
            return refused
        task = self.get(task_id)
        for key, value in changes.items():
            task.pop(key, None)
            if value is not None:
                task[key] = copy.deepcopy(value)
        return {"ok": True, "task": copy.deepcopy(task)}
    def tick(self, brain, task_id, day, by, done):
        if refused := self._write("tick", task_id, day, by, done):
            return refused
        task = self.get(task_id)
        if not day:
            task["status"], task["done_by"] = ("done" if done else "open"), by
        elif done:
            task.setdefault("done_dates", {})[day] = {"by": by}
        else:
            task.get("done_dates", {}).pop(day, None)
        return {"ok": True, "task": copy.deepcopy(task)}
    def remove(self, brain, task_id):
        if refused := self._write("remove", task_id):
            return refused
        self.tasks = [t for t in self.tasks if t["id"] != task_id]
        return {"ok": True}
    def new_tag(self, brain, name, color):
        if name in self.deny:
            return {"ok": False, "error": "no"}
        tag = {"id": f"p{len(self.tags) + 1}", "name": name, "color": color}
        self.tags.append(tag)
        self.writes.append(("new_tag", name, color))
        return {"ok": True, "tag": dict(tag)}
    def occurs(self, rule, anchor, day):
        a, d = date.fromisoformat(anchor), date.fromisoformat(day)
        if not rule or d < a:
            return False
        n, unit = rule.get("n") or 1, rule["unit"]
        if unit == "day":
            return (d - a).days % n == 0
        if unit == "week":
            days = rule.get("days") or [(a.weekday() + 1) % 7]
            return (d.weekday() + 1) % 7 in days and ((d - a).days // 7) % n == 0
        if unit == "month":
            return d.day == a.day and ((d.year - a.year) * 12 + d.month - a.month) % n == 0
        return (d.month, d.day) == (a.month, a.day) and (d.year - a.year) % n == 0
    def habit_state(self, task, day):
        d, streak, done = date.fromisoformat(day), 0, task.get("done_dates") or {}
        if d.isoformat() not in done:
            d -= timedelta(days=1)
        while d.isoformat() in done:
            streak, d = streak + 1, d - timedelta(days=1)
        return {"streak": streak, "frozen": bool(task.get("frozen"))}
    def tags_of(self, task):
        # Old files kept one tag in `project`; the store is the one that knows both forms.
        return list(task.get("tags") or ([task["project"]] if task.get("project") else []))
    def valid(self, kind, text):
        try:
            date.fromisoformat(text) if kind == "date" else datetime.strptime(text, "%H:%M")
            return len(text) == (10 if kind == "date" else 5)
        except ValueError:
            return False

def T(task_id, title, **fields):
    return {"id": task_id, "title": title, **fields}

def R(unit, n=1, days=()):
    return {"unit": unit, "n": n, "days": list(days)}

def seed():
    walked = {"2026-12-21": {"by": "me"}, "2026-12-22": {"by": "me"}}
    return FakePort([
        T("w1", "Tưới vườn rau", date="2026-12-01", repeat=R("day")),
        T("w2", "Tưới chậu lan", date="2026-12-01", repeat=R("day")),
        T("hb", "Đi bộ", date="2026-12-01", time="06:00", repeat=R("day"),
          habit={"start": "2026-12-01", "remind": "auto"}, done_dates=walked),
        T("mt", "Họp nhóm", date="2026-12-07", time="14:00", repeat=R("week", days=[1, 3]), tags=["p1"]),
        T("kk", "Kiểm kho", date="2026-12-04", repeat=R("week", days=[5])),
        T("o1", "Trả tiền điện", date="2026-12-20"),
        T("o2", "Mua quà Tết"),
        T("o3", "Nộp thuế quý", date=TODAY, star=True),
        T("o4", "Gọi nhà cung cấp", date="2026-12-10", status="done"),
        T("o5", "Ký hợp đồng", date="2027-01-15"),
        T("a1", "Gặp chú Bảy", kind="appt", date=TODAY, time="09:00", end="10:30", location="cảng", remind="15"),
        T("a2", "Khám răng", kind="appt", date="2026-12-01", time="08:00", end="09:00"),
        T("a3", "Ăn tối đối tác", kind="appt", date="2026-12-26", time="18:00", end="19:00"),
    ], [{"id": "p1", "name": "Công ty", "color": "#111111"}])

def call(port, turn=None, brain="brainA", **args):
    plugin.wire(port, turn, lambda: NOW[0])
    out = asyncio.run(plugin.handle(args, SimpleNamespace(vault_root=brain)))
    assert isinstance(out, str) and out.split(":")[0] in ("OK", "ERROR", "REFUSED"), out
    assert chr(0x2014) not in out
    return out

def added(port, **args):
    out = call(port, op="add", **args)
    assert out.startswith("OK:"), out
    return port.tasks[-1], out

def by_id(out):
    return {re.search(r"mã: (\w+)", line)[1]: line for line in out.splitlines()[1:]}

def test_contract_manifest_values_and_ceilings():
    raw = open(FOLDER / "plugin.yaml", encoding="utf-8").read()
    meta = dict(line.split(": ", 1) for line in raw.splitlines() if ": " in line and not line.startswith(" "))
    for key in ("slug", "name", "name_en", "version", "author", "min_mode", "enabled", "hooks", "description",
                "description_en"):
        assert key in meta, key
    assert meta["slug"] == "naota-mine" and meta["enabled"] == "true" and meta["min_mode"] == "safe"
    assert meta["name"] == "Việc của tôi và thói quen" and meta["name_en"] == "My tasks and habits"
    assert meta["author"] == "Naota (bundled)" and meta["hooks"] == "[]"
    assert re.search(r"^tools:\n  - naota_mytask\n(?!  - )", raw, re.M)
    assert tuple(map(int, meta["version"].split("."))) > (1, 1, 0)
    assert len(meta["description"]) <= 350 and len(meta["description_en"]) <= 350

def test_contract_register_G2_every_op_declared_schema_types_enums():
    seen = {}
    ctx = SimpleNamespace(register_tool=lambda name, text, fn, **kw: seen.update(name=name, text=text, fn=fn, **kw))
    plugin.register(ctx)
    assert seen["name"] == "naota_mytask" and seen["emoji"] == "✅" and seen["min_mode"] == "readonly"
    assert seen["op_modes"] == {"list": "readonly", "add": "safe", "update": "safe", "delete": "safe",
                                "skip": "safe", "check": "safe", "uncheck": "safe"}
    assert inspect.iscoroutinefunction(seen["fn"]) and len(seen["text"]) <= 1900
    for word in ("naota_task", "naota_schedule", "đoán", "hỏi chủ", "báo tin"):
        assert word in seen["text"], word
    props = plugin.SCHEMA["properties"]
    names = ("op id name title date time end duration kind repeat every days habit location remind notes tags "
             "star status scope")
    assert set(props) == set(names.split()) and plugin.SCHEMA["required"] == ["op"]
    kinds = {k: v["type"] for k, v in props.items()}
    assert kinds["duration"] == kinds["every"] == "integer" and kinds["habit"] == kinds["star"] == "boolean"
    assert all(v == "string" for k, v in kinds.items() if k not in ("duration", "every", "habit", "star"))
    assert props["op"]["enum"] == ["add", "list", "update", "delete", "skip", "check", "uncheck"]
    assert props["kind"]["enum"] == ["task", "appt"] and props["status"]["enum"] == ["done", "open"]
    assert props["repeat"]["enum"] == ["none", "day", "week", "month", "year"]
    assert props["scope"]["enum"] == ["today", "upcoming", "all"]

def test_contract_size_ceilings_and_no_long_dash():
    for name, ceiling in ((FOLDER / "plugin.py", 1000), (__file__, 760)):
        text = open(name, encoding="utf-8").read()
        assert sum(1 for line in text.splitlines() if line.strip()) <= ceiling, name
        assert chr(0x2014) not in text
    assert chr(0x2014) not in open(FOLDER / "plugin.yaml", encoding="utf-8").read()

def test_H14_writes_refused_in_other_turn_H15_list_allowed():
    for op in ("add", "update", "delete", "skip", "check", "uncheck"):
        port = seed()
        out = call(port, turn=lambda ctx: "other", op=op, name="Đi bộ", title="x")
        assert out.startswith("REFUSED:") and port.writes == [] and port.brains == [], op
        for phrase in ("Không có gì bị đổi", "câu trả lời cuối", "naota_task", "naota_schedule"):
            assert phrase in out, phrase
    assert call(seed(), turn=lambda ctx: "other", op="list").startswith("OK:")

def test_H16_unknown_turn_counts_as_owner():
    for probe in (None, lambda ctx: None, lambda ctx: "unknown", lambda ctx: {}):
        port = seed()
        assert call(port, turn=probe, op="check", name="Đi bộ").startswith("OK:") and port.writes

def test_G15_owner_mark_needs_no_background_mark_and_broken_probe_passes():
    def marks(owner, background):
        return lambda ctx: {"owner": owner, "background": background}
    assert call(seed(), turn=marks(True, False), op="check", name="Đi bộ").startswith("OK:")
    assert call(seed(), turn=marks(True, True), op="check", name="Đi bộ").startswith("REFUSED:")
    assert call(seed(), turn=marks(False, False), op="check", name="Đi bộ").startswith("REFUSED:")
    assert call(seed(), turn=lambda ctx: "owner", op="check", name="Đi bộ").startswith("OK:")
    assert call(seed(), turn=lambda ctx: 1 / 0, op="check", name="Đi bộ").startswith("OK:")

def test_G3_gate_order_op_then_turn_then_store():
    def other(ctx):
        return "other"
    assert call(seed(), turn=other, op="nope").startswith("ERROR:")
    assert call(seed(), turn=other, brain="", op="add", title="x").startswith("REFUSED:")
    assert call(FakePort(ready=False), turn=other, op="delete", id="o1").startswith("REFUSED:")

def test_G2_op_spelling_and_missing_arguments():
    assert call(seed(), op="  LIST ").startswith("OK:")
    for out in (call(seed()), call(seed(), op="rename")):
        assert out.startswith("ERROR:") and all(op in out for op in plugin.OPS)
    plugin.wire(seed(), None, lambda: NOW[0])
    assert asyncio.run(plugin.handle(None, SimpleNamespace(vault_root="b"))).startswith("ERROR:")

def test_S8_no_brain_never_falls_back():
    for brain in ("", None, "  "):
        port = seed()
        out = call(port, brain=brain, op="list")
        assert out.startswith("ERROR:") and "bộ não" in out and port.brains == []

def test_S8_store_not_ready_not_wired_or_crashing():
    assert "thử lại sau" in call(FakePort(ready=False), op="list")
    assert call(None, op="list").startswith("ERROR:")
    port = seed()
    port.load = lambda brain: 1 / 0
    assert call(port, op="list").startswith("ERROR:")

def test_S8_store_refusal_passed_verbatim_and_G14_no_reason():
    port = seed()
    port.deny["add"] = "Đã đủ 2.000 việc"
    assert call(port, op="add", title="x") == "ERROR: Kho việc từ chối: Đã đủ 2.000 việc"
    for store_op, op, word in (("add", "add", "thêm"), ("edit", "update", "sửa"), ("remove", "delete", "xoá"),
                               ("tick", "check", "tick"), ("edit", "skip", "bỏ qua")):
        port = seed()
        port.deny[store_op] = ""
        out = call(port, op=op, id="kk" if op == "skip" else "o1", title="y", notes="z")
        assert out.startswith("ERROR:") and f"không {word} được" in out, out

def test_G1_today_is_the_owners_day_else_machine_time():
    port = seed()
    assert TODAY in call(port, op="check", name="đi bộ")
    assert port.writes == [("tick", "hb", TODAY, "naota", True)]
    for tz, day in (("+07:00", TODAY), ("UTC-5", "2026-12-22"), (timezone.utc, "2026-12-22")):
        assert f"Hôm nay {day}" in call(FakePort(tz=tz), op="list"), tz
    for tz in (None, "", "Not/AZone"):
        assert f"Hôm nay {NOW[0].astimezone().date().isoformat()}" in call(FakePort(tz=tz), op="list")

def test_H1_add_plain_task_G4_not_from_naota():
    port = FakePort()
    task, out = added(port, title="  Mua   sơn ", notes="2 thùng")
    assert task == {"id": "n1", "title": "Mua sơn", "kind": "task", "from_naota": False, "notes": "2 thùng"}
    assert "chưa hẹn ngày" in out and "tab Việc của tôi" in out and "trang Nhiệm vụ" in out and "mã: n1" in out
    assert call(port, op="add").startswith("ERROR:") and call(port, op="add", title="  ").startswith("ERROR:")

def test_H1_G4_habit_or_repeat_without_date_starts_today():
    task, out = added(FakePort(), title="Uống nước", habit=True)
    assert task["repeat"] == R("day") and task["date"] == TODAY
    assert task["habit"] == {"start": TODAY, "remind": "auto"} and "thói quen" in out and "lặp hằng ngày" in out
    task, out = added(FakePort(), title="Họp", repeat="week", every=2, days="T3, thứ năm")
    assert task["date"] == TODAY and task["repeat"] == R("week", 2, [2, 4]) and "habit" not in task
    assert "lặp mỗi 2 tuần vào Thứ Ba, Thứ Năm" in out
    for extra in ({"days": "T3"}, {"every": 2}, {"every": 1}):  # no repeat, no habit: a plain task that says so
        task, out = added(FakePort(), title="Họp", **extra)
        assert "repeat" not in task and "date" not in task and "| việc |" in out and "lặp" not in out, extra
    assert added(FakePort(), title="Họp", habit=True, days="T3", every=1)[0]["repeat"] == R("day")

def test_H2_appointment_needs_date_and_start_defaults_60_and_15():
    port = FakePort()
    for extra in ({}, {"date": TODAY}, {"time": "09:00"}):
        out = call(port, op="add", title="Gặp", kind="appt", **extra)
        assert out.startswith("ERROR:") and "hỏi chủ" in out
    assert port.writes == []
    task, out = added(FakePort(), title="Gặp chú Bảy", kind="appt", date="2026-12-24", time="9:00", location="cảng")
    assert (task["time"], task["end"], task["remind"], task["location"]) == ("09:00", "10:00", "15", "cảng")
    assert "09:00-10:00" in out and "tại cảng" in out and "nhắc trước 15 phút" in out and "lịch hẹn" in out

def test_H2_end_from_duration_or_end_and_never_past_midnight():
    base = dict(title="Gặp", kind="appt", date="2026-12-24")
    assert added(FakePort(), time="09:00", duration=90, **base)[0]["end"] == "10:30"
    assert added(FakePort(), time="09:00", end="11:15", duration=30, **base)[0]["end"] == "11:15"
    assert added(FakePort(), time="23:30", **base)[0]["end"] == "23:59"
    assert added(FakePort(), time="22:59", **base)[0]["end"] == "23:59"
    assert added(FakePort(), time="22:58", **base)[0]["end"] == "23:58"

def test_G5_end_not_after_start_minimum_length_remind_text_zero_kept():
    base = dict(title="Gặp", kind="appt", date="2026-12-24", time="09:00")
    assert added(FakePort(), end="09:00", **base)[0]["end"] == "10:00"
    assert added(FakePort(), end="08:00", duration=45, **base)[0]["end"] == "09:45"
    for minutes, end in ((4, "09:05"), (5, "09:05"), (6, "09:06"), (10, "09:10"), (0, "10:00"), (-30, "10:00"),
                         ("x", "10:00"), ("", "10:00"), ("10", "09:10")):
        assert added(FakePort(), duration=minutes, **base)[0]["end"] == end, minutes
    base = dict(title="Gặp", kind="appt", date="2026-12-24", time="09:00")
    assert added(FakePort(), remind="0", **base)[0]["remind"] == "0"
    assert added(FakePort(), remind=0, **base)[0]["remind"] == "0"
    assert added(FakePort(), remind=30, **base)[0]["remind"] == "30"
    assert "không nhắc trước" in added(FakePort(), remind="0", **base)[1]
    for word, kept in (("none", "0"), ("không", "0"), ("Không nhắc", "0"), ("khỏi nhắc", "0"), ("off", "0"), ("", "15"),
                       ("15 phút", "15"), ("trước 20 phút", "20"), ("30 phút trước giờ hẹn", "30"), ("45m", "45"),
                       ("1 tiếng", "60"), ("1 ngày", "1440"), ("0 phút", "0")):
        assert added(FakePort(), remind=word, **base)[0]["remind"] == kept, word
    for word in ("sớm", "-5", "1 tiếng rưỡi", "1 tiếng 30 phút"):
        assert call(FakePort(), op="add", remind=word, **base).startswith("ERROR:"), word
    assert "remind" not in added(FakePort(), title="A", remind="")[0]

def test_G4_star_only_on_one_off_and_habit_on_appointment():
    assert added(FakePort(), title="A", star=True)[0]["star"] is True
    for extra in ({"repeat": "day"}, {"kind": "appt", "date": TODAY, "time": "09:00"}, {"habit": True}):
        task, out = added(FakePort(), title="A", star=True, **extra)
        assert "star" not in task and "sao chỉ dành cho việc một lần" in out
    task, out = added(FakePort(), title="Gọi mẹ", kind="appt", date=TODAY, time="20:00", habit=True)
    assert task["repeat"] == R("day") and "habit" not in task and "xem trên lịch" in out

def test_H3_G6_today_default_scope_ticked_skipped_frozen():
    out = call(seed(), op="list")
    rows = by_id(out)
    assert set(rows) == {"w1", "w2", "hb", "mt", "o1", "o2", "o3", "a1"} and f"Hôm nay {TODAY} (Thứ Tư): 8 mục" in out
    assert "QUÁ HẠN từ 2026-12-20" in rows["o1"] and "chưa hẹn ngày" in rows["o2"] and "★ ưu tiên" in rows["o3"]
    assert "hôm nay chưa tick" in rows["w1"] and "14:00" in rows["mt"] and "việc lặp" in rows["mt"]
    assert "09:00-10:30" in rows["a1"] and "tại cảng" in rows["a1"] and "lịch hẹn" in rows["a1"]
    assert "thói quen" in rows["hb"] and "chuỗi 2 ngày" in rows["hb"] and "đóng băng" not in rows["hb"]
    port = seed()
    port.get("w1")["done_dates"] = {TODAY: {"by": "me"}}
    port.get("w2")["skip_dates"] = {TODAY: 1}
    port.get("hb")["frozen"] = True
    out = call(port, op="list", scope="today")
    assert "hôm nay đã tick" in out and "mã: w2" not in out and "chuỗi 2 ngày, đang đóng băng" in out

def test_H3_filter_by_name_and_G6_empty_is_said():
    out = call(seed(), op="list", name="TUOI")
    assert "2 mục" in out and "mã: w1" in out and "mã: w2" in out and "mã: hb" not in out
    for scope in ("today", "upcoming", "all"):
        assert "không có mục nào" in call(seed(), op="list", scope=scope, name="zzz")
    assert call(FakePort(), op="list") == f"OK: Hôm nay {TODAY} (Thứ Tư): không có mục nào."
    assert call(seed(), op="list", scope="week").startswith("ERROR:")

def test_H3_G6_upcoming_default_week_and_occurrence_dates():
    out = call(seed(), op="list", scope="upcoming")
    rows = by_id(out)
    assert f"từ {TODAY} tới hết 2026-12-30" in out
    assert set(rows) == {"w1", "w2", "hb", "mt", "kk", "o1", "o2", "o3", "a1", "a3"}
    assert "các ngày: 2026-12-23, 2026-12-28, 2026-12-30" in rows["mt"] and "2026-12-25" in rows["kk"]
    assert "2026-12-29 và còn 1 ngày nữa" in rows["w1"] and "2026-12-30" not in rows["w1"]
    assert "QUÁ HẠN từ 2026-12-20" in rows["o1"] and "2026-12-26" in rows["a3"] and "18:00-19:00" in rows["a3"]

def test_H3_upcoming_drops_skipped_days_and_marks_ticked():
    port = seed()
    port.get("kk")["skip_dates"] = {"2026-12-25": 1}
    port.get("mt")["skip_dates"] = {"2026-12-28": 1}
    port.get("mt")["done_dates"] = {TODAY: {"by": "me"}}
    out = call(port, op="list", scope="upcoming")
    assert "mã: kk" not in out and "các ngày: 2026-12-23 (đã tick), 2026-12-30 |" in out

def test_S11_upcoming_day_count_bounds():
    for days, last in ((None, "2026-12-30"), ("7", "2026-12-30"), ("x", "2026-12-30"), ("0", "2026-12-24"),
                       ("-3", "2026-12-24"), ("1", "2026-12-24"), ("60", "2027-02-21"), ("61", "2027-02-21"),
                       (900, "2027-02-21"), ("59", "2027-02-20")):
        extra = {} if days is None else {"days": days}
        assert f"tới hết {last}" in call(FakePort(), op="list", scope="upcoming", **extra), days

def test_G6_all_lists_open_items_with_total():
    out = call(seed(), op="list", scope="all")
    ids = set(re.findall(r"mã: (\w+)", out))
    assert ids == {t["id"] for t in seed().tasks} - {"o4"} and "Tất cả mục đang mở: 12 mục." in out
    assert ('- "Họp nhóm" | việc lặp | từ 2026-12-07 | 14:00 | lặp hằng tuần vào Thứ Hai, Thứ Tư | '
            "tag: Công ty | mã: mt") in out

def test_S11_every_scope_shows_every_item():
    for count in (200, 201, 350):
        port = FakePort([T(f"t{i}", f"Việc {i:03d}") for i in range(count)])
        for scope in ("today", "upcoming", "all"):
            out = call(port, op="list", scope=scope)
            assert set(by_id(out)) == {f"t{i}" for i in range(count)} and f": {count} mục." in out, (scope, count)
        assert len(by_id(call(port, op="list", scope="all", name="việc"))) == count

def test_S11_full_store_of_2000_listed_under_two_seconds():
    done = {(date(2026, 12, 22) - timedelta(days=i)).isoformat(): {"by": "me"} for i in range(365)}
    shapes = ({}, {"date": TODAY, "time": "08:00"}, {"date": "2025-12-01", "repeat": R("day"), "done_dates": done},
              {"date": "2025-12-01", "repeat": R("day"), "habit": {"start": "2025-12-01"}, "done_dates": done},
              {"kind": "appt", "date": TODAY, "time": "09:00", "end": "10:00", "repeat": R("week", days=[1, 3])})
    port = FakePort([T(f"t{i}", f"Việc {i}", tags=[f"p{i % 40}"], **shapes[i % 5]) for i in range(2000)],
                    [{"id": f"p{i}", "name": f"Tag {i}"} for i in range(40)])
    data = port.load("b")
    port.load = lambda brain: data  # time the unit, not the fake store's deep copy
    for args in ({"scope": "today"}, {"scope": "upcoming", "days": "60"}, {"scope": "all"}):
        begun = time.perf_counter()
        out = call(port, op="list", **args)
        spent = time.perf_counter() - begun
        assert len(by_id(out)) == 2000 and "2000 mục" in out and spent < 2, (args, spent)

def test_G7_line_tells_everything_about_an_item():
    port = seed()
    port.get("a1").update(repeat=R("month", 3), tags=["p1"])
    port.get("o4")["star"] = True
    out = call(port, op="list", scope="all", name="chú bảy")
    assert ('- "Gặp chú Bảy" | lịch hẹn lặp | từ 2026-12-23 | 09:00-10:30 | tại cảng | lặp mỗi 3 tháng | '
            "nhắc trước 15 phút | tag: Công ty | mã: a1") in out
    out = call(port, op="update", id="o4", notes="gọi lại")
    assert '"Gọi nhà cung cấp" | việc | 2026-12-10 | ★ ưu tiên | đã xong | mã: o4' in out

def test_S11_old_data_missing_fields_and_old_tag_form():
    # Built by hand from the description: only id and title are certain, tags may sit in an old field.
    port = FakePort([
        {"id": "x1", "title": "Việc cũ"},
        {"id": "x2", "title": "Việc cũ có tag", "project": "p9", "status": "open"},
        {"id": "x3", "title": "Lặp cũ", "repeat": {"unit": "day"}, "done_dates": {TODAY: 1}},
        {"id": "x4", "title": "Lặp cũ bỏ qua", "repeat": {"unit": "day"}, "date": "2026-01-01",
         "skip_dates": {TODAY: 1}},
        {"id": "x5", "title": "Hẹn cũ", "kind": "appt", "date": TODAY},
    ], [{"id": "p9", "name": "Nhà"}])
    today = call(port, op="list")
    assert "4 mục" in today and "mã: x4" not in today and "hôm nay đã tick" in today
    everything = call(port, op="list", scope="all")
    assert '"Việc cũ" | việc | chưa hẹn ngày | mã: x1' in everything and "tag: Nhà" in everything
    assert '"Lặp cũ" | việc lặp | chưa hẹn ngày | lặp hằng ngày | mã: x3' in everything
    assert call(port, op="check", id="x1").startswith("OK:")
    assert call(port, op="skip", id="x4", date="2026-12-24").startswith("OK:")
    assert port.get("x4")["skip_dates"] == {TODAY: 1, "2026-12-24": 1}

def test_H8_G11_name_folding_d_stroke_and_exact_id_wins():
    for name in ("ĐI BỘ", "di bo", "  đi    bộ ", "Di Bô"):
        port = seed()
        assert call(port, op="check", name=name).startswith("OK:") and port.writes[0][1] == "hb", name
    port = seed()
    assert call(port, op="delete", id="o1", name="Đi bộ").startswith("OK:") and port.writes == [("remove", "o1")]
    for bad in ("O1", "o", "o11"):
        out = call(port, op="delete", id=bad, name="Đi bộ")
        assert out.startswith("ERROR:") and "Không thấy" in out and "scope=all" in out
    assert len(port.writes) == 1

def test_H9_exact_beats_partial_and_open_beats_done():
    port = FakePort([T("a", "Họp"), T("b", "Họp nhóm"), T("c", "Gửi báo giá", status="done"), T("d", "Gửi báo giá")])
    assert '"Họp"' in call(port, op="check", name="họp") and port.writes[-1][1] == "a"
    assert call(port, op="update", name="gửi báo", notes="x").startswith("OK:") and port.writes[-1][1] == "d"
    port = FakePort([T("c", "Gửi báo giá", status="done")])
    assert call(port, op="uncheck", name="báo giá").startswith("OK:") and port.get("c")["status"] == "open"

def test_H10_several_matches_change_nothing_and_ask():
    port = seed()
    for op in ("check", "delete", "skip", "update", "uncheck"):
        out = call(port, op=op, name="tưới", notes="x")
        assert out.startswith("ERROR:") and "Có 2 mục" in out and "Hỏi chủ" in out, out
        assert '- "Tưới vườn rau" | việc lặp | 2026-12-01 | mã: w1' in out and "mã: w2" in out
    assert port.writes == []

def test_H10_none_found_short_names_and_S11_ten_shown():
    port = seed()
    out = call(port, op="check", name="bơi")
    assert out.startswith("ERROR:") and "Không thấy" in out and "scope=all" in out
    assert "quá ngắn" in call(port, op="check", name="đ") and "Cần id hoặc name" in call(port, op="check")
    assert call(port, op="check", name="bộ").startswith("OK:")  # two letters is the shortest partial name
    assert call(FakePort([T("q", "Ở")]), op="check", name="o").startswith("OK:")  # an exact name is never too short
    for count, more in ((10, False), (11, True)):
        out = call(FakePort([T(f"t{i}", f"Giao hàng {i}") for i in range(count)]), op="delete", name="giao")
        assert len(re.findall(r"mã: t\d+", out)) == 10 and ("còn 1 mục nữa" in out) is more
    assert port.writes == [("tick", "hb", TODAY, "naota", True)]

def test_H11_G12_tags_by_name_created_or_dropped_when_refused():
    port = seed()
    task, out = added(port, title="A", tags="công ty; Nhà ,, nha, Kho")
    assert task["tags"] == ["p1", "p2", "p3"] and "tag: Công ty, Nhà, Kho" in out
    made = [w for w in port.writes if w[0] == "new_tag"]
    assert made == [("new_tag", "Nhà", "#3b82f6"), ("new_tag", "Kho", "#3b82f6")]
    port = seed()
    port.deny["Xấu"] = True
    task, out = added(port, title="A", tags="Xấu, Công ty")
    assert task["tags"] == ["p1"] and "Không tạo được tag: Xấu" in out
    out = call(port, op="update", id="o1", tags="Xấu, Kho")
    assert out.startswith("OK:") and port.get("o1")["tags"] == ["p2"]

def test_H12_G13_weekdays_sorted_unique_strange_repeat_every_floor():
    spellings = {"T2": 1, "thứ 2": 1, "thứ hai": 1, "mon": 1, "CN": 0, "chủ nhật": 0, "sun": 0, "Thứ Bảy": 6,
                 "t7": 6, "sat": 6, "thu 5": 4, "thu": 4, "THỨ TƯ": 3, "friday": 5, "t3": 2}
    for word, number in spellings.items():
        assert added(FakePort(), title="A", repeat="week", days=word)[0]["repeat"]["days"] == [number], word
    task, _ = added(FakePort(), title="A", repeat="week", days="sun/T7; thứ hai, xyz, 9, T7,cn")
    assert task["repeat"]["days"] == [0, 1, 6]
    assert added(FakePort(), title="A", repeat="week", days="blah")[0]["repeat"]["days"] == []
    for word in ("none", "fortnight", "không"):
        task, _ = added(FakePort(), title="A", repeat=word)
        assert "repeat" not in task and "date" not in task, word
    for every, n in ((0, 1), (-2, 1), ("abc", 1), (1, 1), (3, 3), ("2", 2)):
        assert added(FakePort(), title="A", repeat="month", every=every)[0]["repeat"]["n"] == n, every

def test_H13_dates_and_times_never_guessed():
    port = FakePort()
    for field, bad in (("date", "23/12/2026"), ("date", "2026-02-30"), ("date", "mai"), ("time", "25:00"),
                       ("time", "9h"), ("time", "9:5"), ("end", "trưa")):
        out = call(port, op="add", title="A", **{"time": "08:00", field: bad})
        assert out.startswith("ERROR:") and f'"{bad}"' in out, bad
    assert port.writes == []
    task, _ = added(port, title="A", date="2026-12-31", time="7:05")
    assert task["date"] == "2026-12-31" and task["time"] == "07:05"

def test_H4_only_given_fields_change_and_reply_tells_both():
    port = seed()
    out = call(port, op="update", name="trả tiền điện", date="2026-12-24", time="8:30", title="Trả tiền điện nước")
    assert port.writes == [("edit", "o1", {"title": "Trả tiền điện nước", "date": "2026-12-24", "time": "08:30"})]
    assert "đổi tên thành" in out and "ngày 2026-12-24" in out and "giờ bắt đầu 08:30" in out
    assert 'Bây giờ: "Trả tiền điện nước" | việc | 2026-12-24 | 08:30 | mã: o1' in out

def test_H4_no_field_is_an_error_G8_empty_title_ignored():
    port = seed()
    for extra in ({}, {"title": "  "}):
        assert call(port, op="update", id="o1", **extra).startswith("ERROR:")
    assert call(port, op="update", title="Trả tiền điện").startswith("ERROR:")  # title only finds the item
    assert port.writes == []
    assert "Không có gì phải đổi" in call(port, op="update", id="o1", date="2026-12-20") and port.writes == []

def test_H4_clear_date_time_repeat_with_a_no_word():
    port = seed()
    port.get("o1")["time"] = "08:00"
    call(port, op="update", id="o1", date="không", time="none")
    assert port.writes[-1][2] == {"date": "", "time": ""}
    out = call(port, op="update", id="hb", repeat="none")
    assert port.writes[-1][2] == {"repeat": None, "habit": {"start": "2026-12-01", "remind": "auto", "off": True}}
    assert "thôi lặp" in out and "thôi thói quen" in out and '"Đi bộ" | việc |' in out
    writes = len(port.writes)
    assert call(port, op="update", id="o2", date="", time="", repeat="").startswith("ERROR:")  # blank is not given
    assert len(port.writes) == writes

def test_H4_step_or_weekdays_alone_keep_the_rest_and_anchor_today():
    port = seed()
    call(port, op="update", name="họp nhóm", days="thứ Ba, thứ Năm")
    assert port.writes[-1] == ("edit", "mt", {"repeat": R("week", 1, [2, 4])})
    call(port, op="update", id="mt", every=2)
    assert port.get("mt")["repeat"] == R("week", 2, [2, 4])
    call(port, op="update", id="mt", repeat="week", every=3)
    assert port.get("mt")["repeat"] == R("week", 3, [2, 4])
    call(port, op="update", id="mt", repeat="month")
    assert port.get("mt")["repeat"] == R("month", 1, [])
    before = len(port.writes)
    for extra in ({"id": "o1", "days": "T3"}, {"id": "o1", "every": 2}, {"id": "w1", "days": "T3"},
                  {"id": "kk", "days": "zz"}):
        out = call(port, op="update", **extra)
        assert out.startswith("ERROR:") and ("repeat" in out or "Không hiểu" in out), out
    assert len(port.writes) == before
    port = seed()
    out = call(port, op="update", id="o2", repeat="week", days="T4")
    assert port.writes[-1][2] == {"repeat": R("week", 1, [3]), "date": TODAY} and "làm mốc lặp" in out

def test_H4_to_appointment_needs_date_and_time_and_drops_habit_star():
    port = seed()
    for task_id in ("o2", "o3"):
        out = call(port, op="update", id=task_id, kind="appt", title="Khác")
        assert out.startswith("ERROR:") and "hỏi chủ" in out
    assert port.writes == []
    call(port, op="update", id="o3", kind="appt", time="15:00")
    assert port.writes[-1][2] == {"time": "15:00", "kind": "appt", "star": False, "end": "16:00", "remind": "15"}
    call(port, op="update", id="hb", kind="appt")
    change = port.writes[-1][2]
    assert change["habit"]["off"] is True and change["end"] == "07:00" and change["remind"] == "15"
    port.get("o1").update(time="08:00", remind="45")
    call(port, op="update", id="o1", kind="appt")
    assert "remind" not in port.writes[-1][2]  # a valid reminder is kept (G8)
    assert call(port, op="update", id="a1", date="none").startswith("ERROR:")

def test_H4_moving_an_appointment_keeps_its_length_G8_duration():
    port = seed()
    call(port, op="update", id="a1", time="13:00")
    assert port.writes[-1][2] == {"time": "13:00", "end": "14:30"}
    call(port, op="update", id="a1", time="23:00")
    assert port.get("a1")["end"] == "23:59"
    call(port, op="update", id="a3", duration=45)
    assert port.writes[-1][2] == {"end": "18:45"}
    call(port, op="update", id="a3", time="10:00", end="12:00")
    assert port.writes[-1][2] == {"time": "10:00", "end": "12:00"}
    call(port, op="update", id="a3", end="09:00")  # not after the start: as if not given
    assert port.get("a3")["end"] == "12:00"

def test_H4_habit_off_keeps_settings_on_restores_them():
    port = seed()
    out = call(port, op="update", id="hb", habit=False)
    assert port.writes[-1][2] == {"habit": {"start": "2026-12-01", "remind": "auto", "off": True}}
    assert "tắt thói quen" in out and '"Đi bộ" | việc lặp' in out and port.get("hb")["done_dates"]
    call(port, op="update", id="hb", habit=True)
    assert port.get("hb")["habit"] == {"start": "2026-12-01", "remind": "auto"}
    call(port, op="update", id="o2", habit=True)
    assert port.writes[-1][2] == {"repeat": R("day"), "habit": {"start": TODAY, "remind": "auto"}, "date": TODAY}
    writes = len(port.writes)
    assert call(port, op="update", id="a1", habit=True).startswith("ERROR:")
    assert "Không có gì phải đổi" in call(port, op="update", id="o1", habit=False)  # no habit: no error (G8)
    assert len(port.writes) == writes

def test_H4_star_only_for_one_off_tasks():
    port = seed()
    call(port, op="update", id="o1", star=True)
    assert port.get("o1")["star"] is True
    for task_id in ("w1", "a1", "hb"):
        assert "việc một lần" in call(port, op="update", id=task_id, star=True)
    call(port, op="update", id="o3", repeat="day")
    assert port.get("o3")["star"] is False
    call(port, op="update", id="o1", star=False)
    assert port.get("o1")["star"] is False

def test_H4_status_only_for_one_off_G8_fields_first_then_status():
    port = seed()
    out = call(port, op="update", id="o1", status="done")
    assert port.writes == [("tick", "o1", "", "naota", True)]
    assert "đánh dấu đã xong" in out and "đã xong | mã: o1" in out
    out = call(port, op="update", id="o1", status="open", notes="chờ hoá đơn")
    assert port.writes[1:] == [("edit", "o1", {"notes": "chờ hoá đơn"}), ("tick", "o1", "", "naota", False)]
    assert "ghi chú" in out and "mở lại" in out
    for task_id in ("w1", "hb", "a1"):
        out = call(port, op="update", id=task_id, status="done", notes="x")
        assert out.startswith("ERROR:") and "op=check" in out
    assert call(port, op="update", id="o2", status="xong").startswith("ERROR:") and len(port.writes) == 3

def test_G8_remind_empty_not_given_and_tags_replace():
    port = seed()
    out = call(port, op="update", id="a1", remind="")
    assert out.startswith("ERROR:") and 'notes="none"' in out and port.writes == []
    call(port, op="update", id="a1", remind="20", location="none")
    assert port.writes[-1][2] == {"location": "", "remind": "20"}
    call(port, op="update", id="a1", remind="none")
    assert port.writes[-1][2] == {"remind": "0"}
    out = call(port, op="update", id="mt", tags="Kho")
    assert port.get("mt")["tags"] == ["p2"] and "tag: Kho" in out
    call(port, op="update", id="mt", tags="none")
    assert port.get("mt")["tags"] == []

# What an AI that fills in every parameter sends for the ones the owner never mentioned.
PAD = dict(id="", date="", time="", end="", duration=0, repeat="", every=0, days="", location="", remind="", notes="",
           tags="", status="", scope="", kind="")

def full():
    port = seed()
    port.get("a1").update(notes="mang mẫu", tags=["p1"])
    return port

def test_S2_padding_adds_a_plain_task_or_a_one_hour_appointment():
    for every in (0, 1):
        task, _ = added(FakePort(), **{**PAD, "title": "Mua dây", "every": every, "habit": False, "star": False})
        assert task == {"id": "n1", "title": "Mua dây", "kind": "task", "from_naota": False}
    task, _ = added(FakePort(), **{**PAD, "title": "Mua dây", "time": "09:00"})
    assert "end" not in task
    task, _ = added(FakePort(), **{**PAD, "title": "Gặp", "kind": "appt", "date": TODAY, "time": "09:00"})
    assert task["end"] == "10:00" and task["remind"] == "15"
    assert "tới hết 2026-12-30" in call(seed(), **{**PAD, "op": "list", "scope": "upcoming"})

def test_S2_G8_padding_with_a_real_change_changes_only_that():
    port = full()
    out = call(port, op="update", **{**PAD, "id": "a1", "title": "Gặp anh Bảy"})
    assert port.writes == [("edit", "a1", {"title": "Gặp anh Bảy"})] and "Giữ nguyên ghi chú, chỗ hẹn, tag" in out
    out = call(port, op="update", **{**PAD, "id": "a1", "title": "Gặp anh Bảy"})  # sent twice: nothing is erased
    assert len(port.writes) == 1 and "Không có gì phải đổi" in out and 'notes="none"' in out
    call(port, op="update", **{**PAD, "id": "a1", "time": "13:00"})
    assert port.writes[-1][2] == {"time": "13:00", "end": "14:30"}
    port.get("w1")["repeat"] = R("day", 3)
    call(port, op="update", **{**PAD, "id": "w1", "date": "2026-12-02"})
    assert port.writes[-1][2] == {"date": "2026-12-02"}
    for every in (0, 1):
        call(port, op="update", **{**PAD, "id": "o1", "time": f"0{every + 7}:00", "every": every})
        assert port.writes[-1][2] == {"time": f"0{every + 7}:00"}
    port.get("o1")["notes"] = "hoá đơn"
    call(port, op="update", id="o1", status="done", notes="")
    assert port.get("o1")["notes"] == "hoá đơn" and port.get("o1")["status"] == "done"

def test_G8_blank_alone_clears_and_a_no_word_always_clears():
    port = full()
    out = call(port, op="update", id="a1", notes="")
    assert port.writes == [("edit", "a1", {"notes": ""})] and "xoá ghi chú" in out
    call(port, op="update", name="gặp chú bảy", tags=[], location="")
    assert port.writes[-1][2] == {"location": "", "tags": []}
    port = full()
    call(port, op="update", id="a1", title="Gặp", notes="không", location="none", tags="none")
    assert port.writes == [("edit", "a1", {"title": "Gặp", "notes": "", "location": "", "tags": []})]
    port = full()
    out = call(port, op="update", **{**PAD, "id": "a1"})  # three filled fields, all blank: not clear which one
    assert out.startswith("ERROR:") and 'notes="none"' in out and port.writes == []
    call(port, op="update", **{**PAD, "id": "mt", "kind": "task", "habit": False, "star": False})
    assert port.writes == [("edit", "mt", {"tags": []})]  # only one thing there to clear
    assert call(port, op="update", **{**PAD, "id": "o1"}).startswith("ERROR:") and len(port.writes) == 1

def test_H11_H12_lists_read_like_text():
    port = seed()
    assert added(port, title="A", tags=["Khách sỉ", "Mới", "", None])[0]["tags"] == ["p2", "p3"]
    assert added(port, title="B", tags="Khách sỉ, Mới")[0]["tags"] == ["p2", "p3"]
    call(port, op="update", id="o1", tags=["công ty", "MOI"])
    assert port.get("o1")["tags"] == ["p1", "p3"] and len(port.tags) == 3
    assert added(port, title="C", repeat="week", days=["T3", "thứ năm"])[0]["repeat"]["days"] == [2, 4]
    call(port, op="update", id="mt", days=["T2"])
    assert port.get("mt")["repeat"] == R("week", 1, [1])

def test_H10_item_name_inside_the_owners_sentence():
    for name in ("tưới vườn rau xong rồi", "Anh tuoi vuon rau, xong roi nhé!"):
        port = seed()
        assert call(port, op="check", name=name).startswith("OK:") and port.writes[0][1] == "w1", name
    port = seed()
    out = call(port, op="check", name="tưới vườn rau với tưới chậu lan rồi")
    assert "Có 2 mục" in out and "Hỏi chủ" in out and port.writes == []
    # Whole words only, and a name under five letters is too vague to be found this way.
    port = FakePort([T("a", "Thiền"), T("b", "Họp"), T("c", "Yoga"), T("d", "Đi bộ", status="done"), T("e", "Đi bộ")])
    assert "mã" not in call(port, op="check", name="thiền xong rồi") and port.writes[-1][1] == "a"
    assert call(port, op="check", name="anh đi bộ xong rồi").startswith("OK:") and port.writes[-1][1] == "e"
    for name in ("họp khách xong rồi", "tập yoga rồi", "anh thiềng rồi"):
        assert "Không thấy" in call(port, op="check", name=name), name
    # A longer item holding the words and a shorter one inside them are two candidates: ask.
    port = FakePort([T("a", "Đi bộ"), T("b", "Đi bộ sáng với mẹ")])
    assert "Có 2 mục" in call(port, op="check", name="đi bộ sáng") and port.writes == []
    assert call(port, op="update", title="Đi bộ buổi tối", notes="x").startswith("ERROR:")  # a new name is no selector

def test_S8_one_refused_field_saves_nothing():
    port = seed()
    for extra in ({"date": "2026-13-01"}, {"time": "sáng"}, {"star": True, "repeat": "day"}, {"remind": "x"},
                  {"status": "half"}, {"kind": "meeting"}):
        out = call(port, op="update", id="o1", title="Tên mới", tags="Tag mới", **extra)
        assert out.startswith("ERROR:"), extra
    assert port.writes == [] and len(port.tags) == 1 and port.get("o1")["title"] == "Trả tiền điện"

def test_H5_delete_one_item_and_says_whole_series():
    port = seed()
    out = call(port, op="delete", name="trả tiền điện")
    assert out == 'OK: Đã xoá "Trả tiền điện" | việc | 2026-12-20 | mã: o1.' and len(port.tasks) == 12
    out = call(port, op="delete", name="kiểm kho")
    assert "CẢ CHUỖI" in out and "op=skip" in out and len(port.tasks) == 11

def test_H6_skip_next_unticked_occurrence_keeps_the_rest():
    port = seed()
    out = call(port, op="skip", name="kiểm kho")
    assert port.writes == [("edit", "kk", {"skip_dates": {"2026-12-25": 1}})]
    for phrase in ("2026-12-25 (Thứ Sáu)", "tính là đã xử lý", "không tính vào chuỗi giữ lửa", "Lịch lặp giữ nguyên"):
        assert phrase in out, phrase
    call(port, op="skip", name="kiểm kho")
    assert port.get("kk")["skip_dates"] == {"2026-12-25": 1, "2027-01-01": 1}
    assert port.get("kk")["repeat"] == R("week", 1, [5])
    port.get("w1")["done_dates"] = {TODAY: {"by": "me"}}
    assert "2026-12-24" in call(port, op="skip", id="w1")

def test_H6_G9_given_day_in_schedule_one_off_refused_yearly_found():
    port = seed()
    out = call(port, op="skip", id="kk", date="2026-12-24")
    assert out.startswith("ERROR:") and "không có trong lịch" in out and port.writes == []
    assert call(port, op="skip", id="a1").startswith("ERROR:") and port.writes == []
    assert call(port, op="skip", id="kk", date="2026-12-25").startswith("OK:")
    assert "vốn đã được bỏ qua" in call(port, op="skip", id="kk", date="2026-12-25") and len(port.writes) == 1
    port.get("a3")["repeat"] = R("week")
    assert call(port, op="skip", id="a3").startswith("OK:") and port.get("a3")["skip_dates"] == {"2026-12-26": 1}
    port = seed()
    out = call(port, op="skip", id="o1")
    assert out.startswith("ERROR:") and "op=update" in out and "op=delete" in out
    port = FakePort([T("y", "Sinh nhật mẹ", date="2020-12-22", repeat=R("year"))])
    assert "2027-12-22" in call(port, op="skip", id="y")
    assert "2028-12-22" in call(port, op="skip", id="y")

def test_G9_scan_window_boundary_reaches_a_leap_day():
    saved = NOW[0]
    try:
        NOW[0] = datetime(2028, 3, 1, 3, 0, tzinfo=timezone.utc)
        port = FakePort([T("y", "Ngày nhuận", date="2024-02-29", repeat=R("year"))])
        assert "2032-02-29" in call(port, op="skip", id="y")  # 1460 days ahead, inside 1462
        port = FakePort([T("z", "Xa quá", date="2032-03-01", repeat=R("year"))])
        assert "2032-03-01" in call(port, op="skip", id="z")  # day 1462, the last one looked at
        port = FakePort([T("z", "Xa quá", date="2032-03-02", repeat=R("year"))])
        assert call(port, op="skip", id="z").startswith("ERROR:") and port.writes == []
    finally:
        NOW[0] = saved

def test_H7_tick_one_off_and_repeating_by_naota():
    port = seed()
    out = call(port, op="check", name="trả tiền điện", date="2026-12-01")
    assert port.writes[-1] == ("tick", "o1", "", "naota", True) and "Naota tick theo lời chủ" in out
    assert "không đổi gì" in call(port, op="check", id="o1") and len(port.writes) == 1
    call(port, op="uncheck", id="o1")
    assert port.writes[-1] == ("tick", "o1", "", "naota", False) and port.get("o1")["status"] == "open"
    call(port, op="check", id="w1")
    assert port.writes[-1] == ("tick", "w1", TODAY, "naota", True)
    assert port.get("w1")["done_dates"] == {TODAY: {"by": "naota"}}
    call(port, op="check", id="w1", date="2026-12-20")
    assert port.writes[-1] == ("tick", "w1", "2026-12-20", "naota", True)

def test_H7_G10_habit_streak_who_ticked_no_appointment_no_off_schedule():
    port = seed()
    out = call(port, op="check", name="đi bộ")
    assert "chuỗi 3 ngày" in out and "Naota tick theo lời chủ" in out and "chủ bỏ tick được trên trang" in out
    assert f"tính tới hôm nay {TODAY}" in out
    out = call(port, op="uncheck", name="đi bộ", date="2026-12-22")
    assert 'Đã bỏ tick "Đi bộ" ngày 2026-12-22' in out and "chuỗi 1 ngày" in out
    assert "vốn chưa tick" in call(port, op="uncheck", id="hb", date="2026-12-22")
    port = seed()
    for op in ("check", "uncheck"):
        out = call(port, op=op, id="a1")
        assert out.startswith("ERROR:") and "tự qua khi hết giờ" in out
    assert port.writes == []

def test_H7_skipped_day_and_day_outside_the_schedule_are_ticked():
    port = seed()
    port.get("hb")["skip_dates"] = {TODAY: 1}
    out = call(port, op="check", id="hb")
    assert port.writes == [("tick", "hb", TODAY, "naota", True)] and "chuỗi 3 ngày" in out
    assert "đã được bỏ qua" in out and "không cộng vào chuỗi" not in out
    out = call(port, op="check", id="kk", date="2026-12-26")  # Friday item made up on Saturday
    assert port.writes[-1] == ("tick", "kk", "2026-12-26", "naota", True)
    assert out.startswith("OK:") and "không có trong lịch" in out and "không cộng vào chuỗi" in out
    port.get("w1")["done_dates"] = {TODAY: {}, "2026-12-22": 0}  # the key alone means ticked
    for day in (TODAY, "2026-12-22"):
        assert "vốn đã tick" in call(port, op="check", id="w1", date=day)

if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_") and callable(fn)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
        except Exception as error:  # show every failing case, not only the first
            failed += 1
            print(f"FAIL {name}: {type(error).__name__}: {str(error)[:600]}")
    print(f"{len(tests) - failed} of {len(tests)} tests passed")
    sys.exit(1 if failed else 0)
