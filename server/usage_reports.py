"""Questions the index answers: a period, why tokens were spent, hours, rhythms."""
from __future__ import annotations

import json
import logging
import threading
from collections import OrderedDict, defaultdict
from datetime import datetime, timedelta
from typing import Callable

from usage_common import UsageHost, count, load_object, parse_ts, short_tokens, span_of
from usage_pricing import FREE, PriceTable
from usage_db import LEDGER_NAME, REQUEST_DAY, UsageStore

log = logging.getLogger("naota.usage")

WASTE_RULES = {"min_rewrite_tokens": 20000, "cold_gap_min": 60, "long_context_tokens": 200000}
WINDOW_HOURS = 5
PEAK_DAYS = 60
ANSWERS_KEPT = 64

_BREAKDOWNS = ("by_provider", "by_source", "by_activity", "by_model", "by_project")  # order of the columns
_HOUR = "%Y-%m-%dT%H"
# A company's own logs beat the ledger for the whole day (rows named "__..." are not logs).
_RAW_DAYS = (f"SELECT DISTINCT provider, day FROM file_daily WHERE day BETWEEN ? AND ? AND provider IN ('claude', "
             f"'codex') AND path NOT LIKE '%{LEDGER_NAME}' AND substr(path, 1, 2)<>'__' "
             f"AND input+output+cache_read+cache_create>0")


class UsageReports:
    def __init__(self, host: UsageHost, store: UsageStore, prices: PriceTable):
        self.host, self.store, self.prices = host, store, prices
        self._answers: OrderedDict[tuple, dict] = OrderedDict()
        self._lock = threading.Lock()

    # ---- answering the same question once ----

    def _once(self, question: tuple, compute: Callable[[], object]):
        """The stored answer while index and prices are unchanged; one computation at a time per question."""
        with self._lock:
            slot = self._answers.setdefault(question, {"lock": threading.Lock(), "stamp": None, "text": ""})
            self._answers.move_to_end(question)
            while len(self._answers) > ANSWERS_KEPT:
                self._answers.popitem(last=False)
        with slot["lock"]:
            stamp = (self.store.version(), self.prices.revision())
            if slot["stamp"] != stamp:
                slot["text"] = json.dumps(compute())
                slot["stamp"] = stamp
            return json.loads(slot["text"])  # a fresh copy: callers may edit theirs

    def _daily(self, conn, start: str, end: str) -> list[tuple]:
        """Rows that count between two days: the ledger's own rows make room for raw logs."""
        raw = set(conn.execute(_RAW_DAYS, (start, end)))
        rows = conn.execute(
            "SELECT path, day, provider, source, activity, model, project, COALESCE(input, 0), COALESCE(output, 0), "
            "COALESCE(cache_read, 0), COALESCE(cache_create, 0), COALESCE(turns, 0) "
            "FROM file_daily WHERE day BETWEEN ? AND ?", (start, end))
        return [row for row in rows if not (row[0].endswith(LEDGER_NAME) and (row[2], row[1]) in raw)]

    def _hours(self, start: datetime, end: datetime) -> dict[tuple[str, str], list[int]]:
        """(hour, provider) -> [tokens, turns] from hour to hour, both included."""
        found: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        first, last = start.strftime(_HOUR), end.strftime(_HOUR)
        with self.store.reading() as conn:
            raw = set(conn.execute(_RAW_DAYS, (first[:10], last[:10])))
            for path, hour, provider, tokens, turns in conn.execute(
                    "SELECT path, hour, provider, tokens, turns FROM file_hourly WHERE hour BETWEEN ? AND ?",
                    (first, last)):
                if not (path.endswith(LEDGER_NAME) and (provider, hour[:10]) in raw):
                    total = found[hour, provider]
                    total[0] += tokens or 0
                    total[1] += turns or 0
        return found

    # ---- one period ----

    def summary(self, period: str = "this_month", provider: str = "", project: str = "", today=None) -> dict:
        return self._report(period, provider, project, today)["report"]

    def _report(self, period, provider="", project="", today=None) -> dict:
        span = span_of(period, today or self.host.today())
        return self._once(("summary", period, span.start.isoformat(), span.end.isoformat(), provider, project),
                          lambda: self._compute(period, span, provider or "", project or ""))

    def _compute(self, period, span, provider, project) -> dict:
        start, end, prev_start, prev_end = (day.isoformat() for day in
                                            (span.start, span.end, span.prev_start, span.prev_end))
        wanted = ({provider} if provider else None), ({project, "" if project == "(?)" else project} if project else None)

        def asked(row) -> bool:
            return (not wanted[0] or row[2] in wanted[0]) and (not wanted[1] or (row[6] or "") in wanted[1])

        with self.store.reading() as conn:
            rows = [row for row in self._daily(conn, start, end) if asked(row)]
            before = sum(sum(row[7:11]) for row in self._daily(conn, prev_start, prev_end) if asked(row))
            coverage = self._coverage(conn, start, end, provider, wanted[1])
            waste = self._waste(conn, span, provider, wanted[1])

        groups = {name: {} for name in _BREAKDOWNS}
        days = {(span.start + timedelta(days=index)).isoformat():
                {"claude": 0, "codex": 0, "api": 0, "total": 0, "turns": 0} for index in range(span.days)}
        total, entered = _Bucket(), defaultdict(int)
        places: dict[tuple, list[_Bucket]] = {}  # each combination of keys -> the buckets it feeds
        rates: dict[str, dict] = {}
        for path, date, *keys, fresh, out, read, written, turns in rows:
            source = LEDGER_NAME if path.endswith(LEDGER_NAME) or path.startswith("__") else path
            tokens = fresh + out + read + written
            model = keys[3]
            if model not in rates:
                rates[model] = self.prices.rates(model) or FREE
            price = rates[model]
            cost = (fresh * price["in"] + out * price["out"] + read * price["cache_read"]
                    + written * price["cache_write"]) / 1e6
            keys = tuple(keys)
            buckets = places.get(keys)
            if buckets is None:
                buckets = places[keys] = [total] + [groups[name].setdefault(key or "(?)", _Bucket())
                                                    for name, key in zip(_BREAKDOWNS, keys)]
            for bucket in buckets:
                bucket.tokens += tokens
                bucket.input += fresh
                bucket.output += out
                bucket.read += read
                bucket.written += written
                bucket.turns += turns
                bucket.cost += cost
                bucket.sources.add(source)
            entered[source] += tokens - out
            day = days[date]
            day[keys[0] if keys[0] in ("claude", "codex") else "api"] += tokens
            day["total"] += tokens
            day["turns"] += turns

        whole = total.as_row("")
        read_in = whole["input"] + whole["cache_read"] + whole["cache_create"]
        kpi = {
            "tokens": total.tokens, "tokens_prev": before,
            "delta_pct": round((total.tokens - before) / before * 100, 1) if before else None,
            "per_day_avg": round(total.tokens / span.days, 1),
            "sessions": whole["sessions"], "turns": whole["turns"],
            "avg_per_turn": round(total.tokens / whole["turns"]) if whole["turns"] else 0,
            "avg_per_session": round(total.tokens / whole["sessions"]) if whole["sessions"] else 0,
            "cache_hit": round(whole["cache_read"] / read_in, 4) if read_in else 0,
            "out_in_ratio": round(whole["output"] / whole["input"], 3) if whole["input"] else None,
            "cost_est": whole["cost"],
            **{name: whole[name] for name in ("input", "output", "cache_read", "cache_create")},
        }
        report = {
            "period": period, "range": [start, end], "range_prev": [prev_start, prev_end],
            "filter": {"provider": provider, "project": project}, "coverage": {"improvement": coverage}, "kpi": kpi,
            **{name: sorted((bucket.as_row(key) for key, bucket in found.items()),
                            key=lambda row: (-row["tokens"], row["key"])) for name, found in groups.items()},
            "timeseries": [{"day": day, **numbers} for day, numbers in days.items()], "waste": waste,
        }
        return {"report": report, "largest_source": max(entered.values(), default=0),
                "per_day_before": before / span.prev_days}

    @staticmethod
    def _coverage(conn, start, end, provider, projects) -> dict:
        gaps = 0
        if provider in ("", "claude"):
            gaps = sum(1 for (project,) in conn.execute(
                "SELECT project FROM usage_projection_gaps WHERE day BETWEEN ? AND ?", (start, end))
                if not projects or (project or "") in projects)
        return {"status": "partial" if gaps else "no_known_gaps", "unresolved_observations": gaps,
                "totals": "known_lower_bound" if gaps else "observed", "scope": "improvement_projection"}

    # ---- why tokens were spent ----

    def _waste(self, conn, span, provider, projects) -> dict:
        requests = []
        if provider in ("", "claude"):
            try:
                requests = self._main_requests(conn, span, projects)
            except Exception as error:  # this block may be empty, the page must open
                log.warning("usage: spending reasons unavailable: %s", type(error).__name__)
        start = span.start.isoformat()
        asked = context_sum = 0
        found = {name: [0, 0] for name in ("cold", "model_switch", "long")}
        previous: dict[str, tuple] = {}
        for ts, day, session, model, context, written in requests:
            last, previous[session] = previous.get(session), (ts, model)
            if day < start:
                continue
            asked += 1
            context_sum += context
            if context > WASTE_RULES["long_context_tokens"]:
                _count(found["long"], context)
            if last and written >= WASTE_RULES["min_rewrite_tokens"]:
                if model != last[1]:
                    _count(found["model_switch"], written)
                elif ts - last[0] > WASTE_RULES["cold_gap_min"] * 60:
                    _count(found["cold"], written)
        return {"requests": asked, "input_tokens": context_sum, "rules": dict(WASTE_RULES),
                **{name: {"count": times, "tokens": tokens,
                          "pct": round(tokens / context_sum * 100, 1) if context_sum else 0}
                   for name, (times, tokens) in found.items()}}

    @staticmethod
    def _main_requests(conn, span, projects) -> list[tuple]:
        """(ts, day, session, model, context, written) by time, from one day before the period."""
        found = []
        for (text,) in conn.execute(
                f"SELECT payload FROM usage_cli_requests WHERE {REQUEST_DAY} BETWEEN ? AND ?",
                ((span.start - timedelta(days=1)).isoformat(), span.end.isoformat())):
            row = load_object(text)
            ts, session = parse_ts(row.get("ts")), row.get("session_id")
            if ts is None or not session or row.get("activity") == "subagent":
                continue
            if projects and str(row.get("project") or "") not in projects:
                continue
            written = count(row.get("cache_create"))
            found.append((ts, row["day"], str(session), str(row.get("model") or ""),
                          count(row.get("input")) + count(row.get("cache_read")) + written, written))
        found.sort(key=lambda request: request[0])
        return found

    # ---- advice ----

    def insights(self, period: str = "this_month", today=None, pick=None) -> list[dict]:
        """Advice without the outside one. Thresholds are promised in the user guide."""
        say, answer = pick or self.host.pick, self._report(period, today=today)
        report, kpi = answer["report"], answer["report"]["kpi"]
        total, waste, items = kpi["tokens"], report["waste"], []

        def share(rows: list[dict], wanted: Callable[[str], bool]) -> tuple[int, float]:
            tokens = sum(row["tokens"] for row in rows if wanted(row["key"]))
            return tokens, tokens / total if total else 0

        def add(code: str, level: str, title: str, detail: str) -> None:
            items.append({"code": code, "level": level, "title": title, "detail": detail})

        sent = total - kpi["output"]
        if sent >= 200_000 and kpi["cache_read"] < 0.5 * sent:
            pct = f"{kpi['cache_read'] / sent * 100:.0f}"
            add("cache_low", "warn", say(f"Cache hit thấp ({pct}%)", f"Low cache hit ({pct}%)"),
                say("Đang nạp lại ngữ cảnh nhiều, tốn token. Cân nhắc /compact hoặc chia phiên để tận dụng cache.",
                    "Context is being reloaded a lot, which costs tokens. Consider /compact or splitting the session "
                    "to make use of the cache."))
        tokens, part = share(report["by_activity"], lambda key: key == "background")
        if total and part >= 0.25:
            add("background_heavy", "warn", say(f"Hoạt động ngầm chiếm {part * 100:.0f}% token",
                                                f"Background activity uses {part * 100:.0f}% of tokens"),
                say(f"Loop/lịch chạy nền đang ngốn nhiều ({short_tokens(tokens)}). Xem lại tần suất các loop hoặc "
                    "tắt bớt.",
                    f"Background loops/schedules are using a lot ({short_tokens(tokens)}). Review how often the loops "
                    "run or turn some off."))
        largest = answer["largest_source"]
        if largest >= 1_000_000:
            size = short_tokens(largest)
            add("session_bloat", "warn", say(f"Có phiên phình to ({size} token vào)",
                                             f"A session has grown large ({size} input tokens)"),
                say(f"Một phiên nạp {size} token đầu vào. Cân nhắc tách phiên để giảm chi phí ngữ cảnh.",
                    f"One session loaded {size} input tokens. Consider splitting the session to cut context cost."))
        cold, switch = waste["cold"], waste["model_switch"]
        if cold["tokens"] and cold["tokens"] >= 0.05 * waste["input_tokens"]:
            size = short_tokens(cold["tokens"])
            add("cache_cold", "warn", say(f"Cache nguội ngốn {cold['pct']:.0f}% token vào Claude",
                                          f"Cold cache took {cold['pct']:.0f}% of Claude input tokens"),
                say(f"{cold['count']} lần quay lại chat sau hơn 1 giờ nghỉ phải đọc lại cả mạch ({size} token). Naota "
                    "tự mở mạch mới cho chat dài sau khi nghỉ; muốn giữ mạch thì bật Giữ ấm bộ nhớ đệm trong Đặt "
                    "ngân sách.",
                    f"{cold['count']} times a chat was resumed after more than an hour and re-read its whole thread "
                    f"({size} tokens). Naota opens a fresh thread for long chats after a break; to keep the thread, "
                    "switch on cache keep-warm under Set a budget."))
        per_day, usual = total / len(report["timeseries"]), answer["per_day_before"]
        if usual and per_day >= 1.5 * usual:
            up = f"{(per_day / usual - 1) * 100:.0f}"
            add("spike", "warn", say(f"Token/ngày tăng {up}% so kỳ trước", f"Tokens/day up {up}% on the previous period"),
                say("Mức tiêu thụ tăng đột biến. Kiểm tra nguồn tăng chính ở phần breakdown.",
                    "Usage spiked. Check the main source of the increase in the breakdown."))
        _, part = share(report["by_model"], lambda key: key.startswith("claude-opus"))
        if total and part >= 0.5:
            add("expensive_model", "info", say(f"Opus chiếm {part * 100:.0f}% token",
                                               f"Opus uses {part * 100:.0f}% of tokens"),
                say("Opus đắt gấp nhiều lần sonnet/haiku. Việc nhẹ cân nhắc hạ model ở trang Model.",
                    "Opus costs many times more than sonnet/haiku. For light work, consider a smaller model on the "
                    "Models page."))
        if switch["tokens"] and switch["tokens"] >= 0.03 * waste["input_tokens"]:
            size = short_tokens(switch["tokens"])
            add("cache_model_switch", "info", say(f"Đổi model giữa chat tốn {switch['pct']:.0f}% token vào Claude",
                                                  f"Switching models mid-chat cost {switch['pct']:.0f}% of Claude "
                                                  "input tokens"),
                say("Mỗi model có bộ nhớ đệm riêng, đổi model là đọc lại cả mạch "
                    f"({switch['count']} lần, {size} token). Chọn model trước khi bắt đầu chat.",
                    f"Each model has its own cache, so a switch re-reads the whole thread ({switch['count']} times, "
                    f"{size} tokens). Pick the model before the chat starts."))
        return items

    # ---- by the hour ----

    def _this_hour(self, now: datetime | None) -> datetime:
        return (now or self.host.now()).replace(minute=0, second=0, microsecond=0)

    @staticmethod
    def _wall(moment: datetime) -> datetime:
        return moment.replace(tzinfo=None)

    def window(self, now: datetime | None = None) -> dict:
        """The five hour marks up to the running hour."""
        hour = self._this_hour(now)
        first = hour - timedelta(hours=WINDOW_HOURS - 1)
        found = self._hours(self._wall(first), self._wall(hour)).values()
        return {"tokens": sum(row[0] for row in found), "turns": sum(row[1] for row in found),
                "gio": float(WINDOW_HOURS), "tu": first.strftime(_HOUR), "den": hour.strftime(_HOUR),
                "moc_reset": (first + timedelta(hours=WINDOW_HOURS)).isoformat()}

    def peak(self, now: datetime | None = None) -> dict:
        """The heaviest five consecutive hours of the last 60 days, counted like `window`."""
        hour = self._wall(self._this_hour(now))

        def compute() -> dict:
            by_hour: dict[str, int] = defaultdict(int)
            for (mark, _), (tokens, _) in self._hours(hour - timedelta(days=PEAK_DAYS), hour).items():
                by_hour[mark] += tokens
            best = {"tokens": 0, "hour": "", "gio": float(WINDOW_HOURS)}
            for mark in sorted(by_hour):  # the heaviest stretch can always be moved to end at a used hour
                end = datetime.strptime(mark, _HOUR)
                tokens = sum(by_hour.get((end - timedelta(hours=back)).strftime(_HOUR), 0)
                             for back in range(WINDOW_HOURS))
                if tokens > best["tokens"]:
                    best.update(tokens=tokens, hour=mark)
            return best
        return self._once(("peak", hour.isoformat()), compute)

    def by_hour(self, cap: int = 0, now: datetime | None = None) -> dict:
        """The last 24 hours, the sliding window over them and the busy hours of the past week."""
        hour = self._wall(self._this_hour(now))
        marks = [hour - timedelta(hours=back) for back in range(23, -1, -1)]
        hours = []
        found = self._hours(marks[0] - timedelta(hours=WINDOW_HOURS - 1), hour)
        totals: dict[str, int] = defaultdict(int)
        for (mark, _), (tokens, _) in found.items():
            totals[mark] += tokens
        for moment in marks:
            mark = moment.strftime(_HOUR)
            row = {"hour": mark, "gio": moment.hour, "claude": 0, "codex": 0, "api": 0, "total": 0, "turns": 0}
            for (at, provider), (tokens, turns) in found.items():
                if at == mark:
                    row[provider if provider in ("claude", "codex") else "api"] += tokens
                    row["total"] += tokens
                    row["turns"] += turns
            hours.append(row)
        window = [{"hour": moment.strftime(_HOUR), "gio": moment.hour,
                   "tokens": sum(totals.get((moment - timedelta(hours=back)).strftime(_HOUR), 0)
                                 for back in range(WINDOW_HOURS))} for moment in marks]
        midnight = hour.replace(hour=0)
        week, used = [0] * 24, set()
        for (mark, _), (tokens, _) in self._hours(midnight - timedelta(days=7), midnight - timedelta(hours=1)).items():
            if tokens:
                week[int(mark[11:])] += tokens
                used.add(mark[:10])
        if cap:
            mark = {"tokens": cap, "loai": "tran", "luc": ""}
        else:
            peak = self.peak(now)
            mark = {"tokens": peak["tokens"], "loai": "dinh", "luc": peak["hour"]}
        return {"gio_24": hours, "cua_so": window, "gio_cua_so": WINDOW_HOURS, "moc": mark,
                "nhiet_7": {"tb_moi_gio": [round(tokens / len(used)) if used else 0 for tokens in week],
                            "so_ngay": len(used)}}

    # ---- rhythms ----

    def engine_rhythm(self, period: str = "this_month", today=None) -> list[dict]:
        """What one turn costs on each engine for each kind of work, most tokens a turn first."""
        span = span_of(period, today or self.host.today())

        def compute() -> list[dict]:
            by_model: dict[tuple, list] = defaultdict(lambda: [0] * 5)
            with self.store.reading() as conn:
                for row in self._daily(conn, span.start.isoformat(), span.end.isoformat()):
                    total = by_model[row[2] or "", row[4] or "", row[5]]
                    for index in range(5):
                        total[index] += row[7 + index]
            found: dict[tuple, list] = defaultdict(lambda: [0, 0, 0.0])
            for (provider, activity, model), (*numbers, turns) in by_model.items():  # one price look-up per model
                total = found[provider, activity]
                total[0] += sum(numbers)
                total[1] += turns
                total[2] += self.prices.cost(model, *numbers) or 0.0
            rows = [{"provider": provider, "activity": activity, "tokens": tokens, "turns": turns,
                     "cost": round(cost, 4), "moi_luot": round(tokens / turns), "cost_moi_luot": round(cost / turns, 6)}
                    for (provider, activity), (tokens, turns, cost) in found.items() if turns > 0]
            return sorted(rows, key=lambda row: (-row["moi_luot"], -row["turns"], row["provider"]))
        return self._once(("rhythm", span.start.isoformat(), span.end.isoformat()), compute)

    def app_turns(self, period: str = "this_month", today=None) -> list[dict]:
        """Turns the app itself ran each day: no subagents, nothing the owner typed elsewhere."""
        span = span_of(period, today or self.host.today())

        def compute() -> list[dict]:
            turns: dict[str, int] = defaultdict(int)
            with self.store.reading() as conn:
                for row in self._daily(conn, span.start.isoformat(), span.end.isoformat()):
                    if row[3] == "naota" and row[4] != "subagent":
                        turns[row[1]] += row[11]
            return [{"day": day, "turns": turns[day]} for day in sorted(turns) if turns[day] > 0]
        return self._once(("turns", span.start.isoformat(), span.end.isoformat()), compute)


class _Bucket:
    __slots__ = ("tokens", "input", "output", "read", "written", "turns", "cost", "sources")

    def __init__(self):
        self.tokens = self.input = self.output = self.read = self.written = self.turns = 0
        self.cost, self.sources = 0.0, set()

    def as_row(self, key: str) -> dict:
        return {"key": key, "tokens": self.tokens, "input": self.input, "output": self.output,
                "cache_read": self.read, "cache_create": self.written, "sessions": len(self.sources),
                "turns": self.turns, "cost": round(self.cost, 4)}


def _count(pair: list, tokens: int) -> None:
    pair[0] += 1
    pair[1] += tokens
