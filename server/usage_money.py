"""Money of the usage page: cash, what a plan is worth, the monthly cap and its brake, saving levels."""
from __future__ import annotations

import logging
import math
import threading
from datetime import date
from typing import Mapping

from usage_common import UsageHost, amount_or_none, count, month_end, span_of
from usage_marks import BUDGET, LEVEL, UsageMarks
from usage_reports import UsageReports

log = logging.getLogger("naota.usage")

NEAR, FULL = "sap_het", "het"
_ON = {"1", "true", "on", "yes", "co", "có"}
_REPORT_OFF = {"0", "off", "tat", "tắt", "khong", "không"}
_FEES_FRESH = 600  # seconds: measuring touches the whole tool set
_WHOLE_MONTHS = ("this_month", "last_month")

PERIOD_NAMES = {
    "today": ("Hôm nay", "Today"), "yesterday": ("Hôm qua", "Yesterday"),
    "this_week": ("Tuần này", "This week"), "last_week": ("Tuần trước", "Last week"),
    "this_month": ("Tháng này", "This month"), "last_month": ("Tháng trước", "Last month"),
    "last_3_months": ("3 tháng qua", "Past 3 months"), "this_year": ("Năm nay", "This year"),
}


def dollars(value: float) -> str:
    return f"${value:,.2f}"


def tokens_in_words(tokens: int, pick) -> str:
    """1.2 triệu / 1.2M, as people say it."""
    for size, vi, en, digits in ((10 ** 9, " tỉ", "B", 1), (10 ** 6, " triệu", "M", 1), (10 ** 3, " nghìn", "K", 0)):
        if tokens >= size * 0.9995:
            return f"{tokens / size:.{digits}f}{pick(vi, en)}"
    return str(int(tokens))


def forecast(period: str, tokens: float, cost: float, today) -> dict:
    """The whole period at the pace so far; {co: False} when the period is over or cannot be told."""
    try:
        today = date.fromisoformat(today) if isinstance(today, str) else today
        span = span_of(period, today)
        ends = {"this_week": 7, "this_month": month_end(today).day,
                "this_year": (date(today.year, 12, 31) - span.start).days + 1}
        whole, left = ends[period], ends[period] - span.days
    except (ValueError, TypeError, AttributeError, KeyError):
        return {"co": False}
    if left <= 0:
        return {"co": False}
    return {"co": True, "tokens": round(tokens * whole / span.days), "cost": round(cost * whole / span.days, 2),
            "het_ngay": date.fromordinal(span.start.toordinal() + whole - 1).isoformat(),
            "con_ngay": left, "da_qua_ngay": span.days, "ca_ky_ngay": whole}


class UsageMoney:
    def __init__(self, host: UsageHost, reports: UsageReports, marks: UsageMarks, scan):
        self.host, self.reports, self.marks, self._scan = host, reports, marks, scan
        self._fees: dict[str, tuple[float, Mapping]] = {}
        self._brake = {"bat": False, "ly_do": "", "ts": 0.0}
        self._told: set[str] = set()  # guards against repeats when a mark cannot be written
        self._lock = threading.RLock()
        self.last_check = 0.0         # for the background loop; it decides when to call again

    # ---- settings ----

    def settings(self) -> dict:
        stored = self.host.read_settings() or {}
        report = stored.get("bao_cao_tuan")
        return {"gia_goi_thang_usd": amount_or_none(stored.get("gia_goi_thang_usd")) or 0,
                "ngan_sach_thang_usd": amount_or_none(stored.get("ngan_sach_thang_usd")) or 0,
                "tran_5h": count(stored.get("tran_5h")), "tu_phanh": stored.get("tu_phanh") is True,
                "bao_cao_tuan": report if isinstance(report, str) else ""}

    def save(self, form: Mapping[str, str | None]) -> dict:
        """Store what the form filled in; an empty box keeps what is there, only 0 clears."""
        say = self.host.pick
        with self._lock:
            before = self.settings()
            patch: dict = {}
            for name in ("gia_goi_thang_usd", "ngan_sach_thang_usd", "tran_5h"):
                number = _number(form.get(name))
                if number is not None:
                    patch[name] = int(number) if name == "tran_5h" or number == int(number) else number
            switch, report = (str(form.get(name) or "").strip() for name in ("tu_phanh", "bao_cao_tuan"))
            if switch:
                patch["tu_phanh"] = switch.lower() in _ON
            if report:
                known = report.lower()
                patch["bao_cao_tuan"] = "" if known in _REPORT_OFF else "auto" if known == "auto" else report
            if patch:
                self.host.write_settings(patch)
            now = {**before, **patch}
            old, new = before["ngan_sach_thang_usd"], now["ngan_sach_thang_usd"]
            if old != new:
                self.marks.add(BUDGET, _short_dollars(old), _short_dollars(new),
                               "Đổi trần tiền tháng")
        self.check_budget(tell=False)
        warnings = []
        if new or now["bao_cao_tuan"]:
            reachable, lacking = self._phone()
            if not reachable:
                warnings.append(say(f"Chưa đấu Telegram hoặc Zalo ({lacking or 'chưa bật kênh nào'}) nên báo cáo và cảnh "
                                    "báo ngân sách chỉ nằm trong hòm thư trên dashboard, không tới được điện thoại.",
                                    f"Telegram or Zalo is not connected ({lacking or 'no channel is on'}), so reports "
                                    "and budget alerts stay in the dashboard inbox and cannot reach your phone."))
        if new and not now["tu_phanh"]:
            warnings.append(say("Tự phanh đang tắt, nên chạm trần Naota chỉ nhắc chứ không dừng tiêu tiền.",
                                "Auto-brake is off, so when the cap is hit Naota only reminds you and does not stop "
                                "spending."))
        return {"ok": True, **now, "dang_phanh": self.brake(), "canh_bao": warnings}

    def _phone(self) -> tuple[bool, str]:
        try:
            reachable, lacking = self.host.phone_channel()
            return bool(reachable), str(lacking or "")
        except Exception as error:
            log.warning("phone channel unknown: %s", type(error).__name__)
            return True, ""

    # ---- cap and brake ----

    def cash(self, period: str) -> float:
        """USD really paid: only providers charging per token."""
        return split_money(self.reports.summary(period))[0]

    def budget_state(self, period: str = "this_month") -> dict:
        """Always this month's cap. The forecast is given only while looking at this month."""
        cap = self.settings()["ngan_sach_thang_usd"]
        try:
            spent = self.cash("this_month")
        except Exception as error:  # an unreadable sum counts as nothing spent, as agreed
            log.warning("spending unreadable: %s", type(error).__name__)
            spent = 0.0
        if not cap:
            return {"co": False, "da_tieu": round(spent, 2)}
        share, ahead = spent / cap, 0.0
        if period == "this_month":
            guess = forecast("this_month", 0, spent, self.host.today())
            ahead = guess["cost"] if guess["co"] else round(spent, 2)
        return {"co": True, "tran": round(cap, 2), "da_tieu": round(spent, 2), "con": round(max(cap - spent, 0), 2),
                "ty_le": round(share, 4), "muc_do": FULL if share >= 1 else NEAR if share >= 0.8 else "ok",
                "du_bao": ahead, "du_bao_vuot": ahead > cap}

    def brake(self) -> dict:
        """Whether background work must avoid paid routes. Answers from memory: every job asks."""
        return dict(self._brake)

    def check_budget(self, tell: bool = True) -> dict | None:
        """Recount the brake and, when `tell`, warn once a month per level. Never raises."""
        if tell:
            self.last_check = self.host.clock()
            if (_try(self.settings) or {}).get("ngan_sach_thang_usd"):
                self._scan()  # nobody may have opened the page for days
        with self._lock:
            try:
                settings, state = self.settings(), self.budget_state()
            except Exception as error:
                log.warning("budget not checked: %s", type(error).__name__)
                return None
            on = settings["tu_phanh"] and state.get("muc_do") == FULL
            if on != self._brake["bat"]:
                reason = (f"đã tiêu ${state['da_tieu']:.2f} trên trần ${state['tran']:.2f} tháng này" if on else "")
                self._brake = {"bat": on, "ly_do": reason, "ts": self.host.clock()}
            if tell and state.get("muc_do") in (NEAR, FULL):
                self._warn(state, settings["tu_phanh"])
            return state

    def _warn(self, state: dict, brakes: bool) -> None:
        level, today = state["muc_do"], self.host.today()
        told = f"{today:%Y-%m}:{level}"
        if told in self._told or self.marks.has_this_month(today, level):
            return
        spent, cap = f"${state['da_tieu']:.2f}", f"${state['tran']:.2f}"
        if level == NEAR:
            weight, text = "important", (f"Ngân sách API tháng này đã dùng {state['ty_le'] * 100:.0f}%: {spent} trên "
                                         f"trần {cap}. Còn ${state['con']:.2f}.")
        else:
            after = ("Naota đã tự chuyển việc nền sang đường không tốn tiền." if brakes else
                     "Tự phanh đang tắt nên việc nền vẫn tiêu tiền như thường.")
            weight, text = "urgent", f"Ngân sách API tháng này đã hết: tiêu {spent} trên trần {cap}.\n{after}"
        if self.send(text, weight):
            self._told.add(told)
            self.marks.add(BUDGET, "", level, f"Nhắc ngân sách: {level}")

    def send(self, text: str, level: str, to: str | None = None) -> bool:
        try:
            return self.host.notify(text, kind="system", source="cost", level=level, to=to) is not False
        except Exception as error:
            log.warning("cost message not sent: %s", type(error).__name__)
            return False

    # ---- what the saving level spares ----

    def _level_fees(self, brain: str) -> dict[str, int]:
        """Fixed tokens per turn of every level, measured again only after ten minutes."""
        now = self.host.clock()
        at, raw = self._fees.get(brain, (-math.inf, {}))
        if now - at >= _FEES_FRESH:
            try:
                raw = self.host.level_costs(brain) or {}
                self._fees[brain] = (now, raw)
            except Exception as error:
                log.warning("level costs not measured: %s", type(error).__name__)
        fees = {}
        for level, row in (raw.get("muc") or {}).items():
            if isinstance(row, Mapping) and row.get("token_moi_request") is not None:
                fees[level] = count(row["token_moi_request"])
        for level, tokens in (raw.get("phi_tinh_cong_don") or {}).items():
            if tokens is not None:
                fees[level] = count(tokens)
        return fees

    def savings(self, period: str, brain: str = "brain") -> dict:
        """Tokens not sent, had the level been Off all along. A comparison, not a bill."""
        turns = self.reports.app_turns(period)
        level, fees = self.host.current_level() or "off", self._level_fees(brain)
        price, source = self.host.main_price() or (0, "mac_dinh")
        price, total = amount_or_none(price) or 0, sum(row["turns"] for row in turns)
        answer = {"token": 0, "so_luot": total, "moi_luot": 0, "phi_goc": fees.get("off", 0),
                  "phi_dang_chay": fees.get(level, 0), "phan_tram": 0, "muc_chinh": level, "theo_ngay": [],
                  "suy_doan": False, "du_du_lieu": False, "khong_do_duoc": level not in fees,
                  "tien": {"usd": 0, "gia_1m_usd": price}, "nguon_gia": source,
                  "nhan_muc": (self.host.level_names() or {}).get(level) or level}
        history = self.marks.read(kind=LEVEL)
        levels, by_level = _levels_by_day([row["day"] for row in turns], history, level), {}
        for row in turns:
            by_level[levels[row["day"]]] = by_level.get(levels[row["day"]], 0) + row["turns"]
        answer["muc_chinh"] = max(by_level, key=by_level.get) if by_level else level
        if answer["khong_do_duoc"]:
            return answer
        base = fees.get("off", 0)
        for row in turns:
            that_day = levels[row["day"]]
            spared = max(base - fees[that_day], 0) if that_day in fees else 0
            answer["theo_ngay"].append({"day": row["day"], "muc": that_day, "turns": row["turns"],
                                        "token": spared * row["turns"]})
        token = sum(row["token"] for row in answer["theo_ngay"])
        answer.update(
            token=token, moi_luot=round(token / total) if total else 0,
            phan_tram=round((1 - fees[level] / base) * 100) if base else 0,
            suy_doan=not history, du_du_lieu=bool(base and total),
            tien={"usd": round(token * price / 1e6, 4), "gia_1m_usd": price})
        return answer

    # ---- the top of the page ----

    def overview(self, period: str = "this_month", brain: str = "brain") -> dict:
        report, settings = self.reports.summary(period), self.settings()
        kpi, (cash, worth) = report["kpi"], split_money(report)
        price = settings["gia_goi_thang_usd"]
        comparable = bool(price) and period in _WHOLE_MONTHS
        start, end = report["range"]
        saved = _try(lambda: self.savings(period, brain))
        balance = _try(self.host.openrouter_balance)
        answer = {
            "period": period, "range": report["range"], "ten_ky": self.host.pick(*PERIOD_NAMES[period]),
            "engine": _try(self.host.engine_info) or {},
            "tien": {"that": {"usd": round(cash, 4), "usd_thang": round(self.cash("this_month"), 4),
                              "openrouter": balance or None},
                     "quy_doi": {"usd": round(worth, 2)},
                     "goi": {"gia_thang_usd": price, "so_duoc": comparable,
                             "roi_lan": round(worth / price, 1) if comparable else 0}},
            "ngan_sach": {**self.budget_state(period), "tu_phanh": settings["tu_phanh"], "dang_phanh": self.brake()},
            "tiet_kiem": saved or {},
            "cua_so": _try(lambda: self._window(settings["tran_5h"])) or {},
            "cache": {"ty_le": kpi["cache_hit"], "token": kpi["cache_read"], "usd": self._cache_money(report)},
            "du_bao": forecast(period, kpi["tokens"], cash, self.host.today()),
            "luot": {"so_luot": kpi["turns"], "moi_luot": kpi["avg_per_turn"]},
            "nhip_engine": _try(lambda: self.reports.engine_rhythm(period)) or [],
            "bao_cao_tuan": settings["bao_cao_tuan"], "moc": self.marks.read(start, end),
        }
        answer["cau"] = self._headline(answer)
        return answer

    def _window(self, cap: int) -> dict:
        window, peak = self.reports.window(), self.reports.peak()
        against = cap or peak["tokens"]
        return {**window, "dinh": peak["tokens"], "dinh_luc": peak["hour"], "tran_khai": cap, "moc_so_sanh": against,
                "ty_le": round(window["tokens"] / against, 4) if against else 0}

    def _cache_money(self, report: dict) -> float:
        saved = 0.0
        for row in report["by_model"]:
            rates = self.reports.prices.rates(row["key"])
            if rates:
                saved += row["cache_read"] * max(rates["in"] - rates["cache_read"], 0) / 1e6
        return round(saved, 4)

    def _headline(self, answer: dict) -> str:
        say, money, saved = self.host.pick, answer["tien"], answer["tiet_kiem"]
        worth, plan, cash = money["quy_doi"]["usd"], money["goi"], money["that"]["usd"]
        name, parts = answer["ten_ky"], []
        if plan["so_duoc"]:
            price, value = f"${plan['gia_thang_usd']:g}", f"${worth:,.0f}"
            parts.append(say(f"{name} bạn trả {price} tiền gói, lượng việc đã chạy nếu tính theo giá API đáng {value}",
                             f"{name} you paid {price} for the plan, and the work done would be worth {value} at API "
                             "prices") + plan_verdict(plan["roi_lan"], say))
        elif worth:
            parts.append(say(f"{name} lượng việc đã chạy quy theo giá API là khoảng {dollars(worth)}.",
                             f"{name} the work done comes to about {dollars(worth)} at API prices."))
        parts.append(say(f"Tiền mặt thật đã tiêu: {dollars(cash)}.", f"Real cash spent: {dollars(cash)}.") if cash
                     else say("Chưa có nhánh nào tính tiền theo token, nên tiền mặt thật là $0.",
                              "Nothing is billed per token yet, so real cash spent is $0."))
        if saved.get("token"):
            spared = tokens_in_words(saved["token"], say)
            parts.append(say(f"Chế độ tiết kiệm đã tránh được {spared} token.",
                             f"Saving mode avoided {spared} tokens."))
        return " ".join(parts)


def plan_verdict(times: float, say) -> str:
    """The sentence customers read about their plan; its limits are a promise."""
    if times >= 1.2:
        return say(f", tức gói đang lời {times:g} lần.", f", so the plan is paying off {times:g} times over.")
    if times >= 0.8:
        return say(", tức gói đang hoà vốn so với giá API.", ", so the plan is breaking even against API prices.")
    if times:
        return say(", tức với nhịp dùng này thì gói đang đắt hơn trả theo API.",
                   ", so at this pace the plan costs more than paying per API call.")
    return "."


def split_money(report: dict) -> tuple[float, float]:
    """(cash, worth of everything else). The two are never added together."""
    cash = sum(row["cost"] for row in report["by_provider"] if row["key"] == "api")
    return cash, sum(row["cost"] for row in report["by_provider"] if row["key"] != "api")


def _short_dollars(value: float) -> str:
    return f"${value:g}" if value < 1e5 else f"${value:.0f}"


def _number(text) -> float | None:
    try:
        number = float(str(text if text is not None else "").strip().replace(",", ""))
    except ValueError:
        return None
    return max(number, 0) if math.isfinite(number) else None


def _levels_by_day(days: list[str], history: list[dict], now: str) -> dict[str, str]:
    """Level of each day, walking back from the running one: a day with switches has the level it ended on."""
    marks, level, found = sorted(history, key=lambda mark: mark["day"]), now, {}
    for day in sorted(days, reverse=True):
        while marks and marks[-1]["day"] > day:
            level = marks.pop()["tu"] or level
        found[day] = level
    return found


def _try(ask):
    """A side answer of the page; missing beats taking the page down."""
    try:
        return ask()
    except Exception as error:
        log.warning("usage page part missing: %s", type(error).__name__)
        return None
