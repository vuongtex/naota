"""The report in plain words, for the page and for the Monday message. Vietnamese only for now."""
from __future__ import annotations

import logging
import threading

from usage_marks import BUDGET
from usage_money import PERIOD_NAMES, UsageMoney, split_money, dollars, tokens_in_words

log = logging.getLogger("naota.usage")


def _vi(vi: str, en: str) -> str:
    return vi


class UsageLetter:
    def __init__(self, money: UsageMoney, scan):
        self.money, self._scan = money, scan
        self.host, self.reports = money.host, money.reports
        self._sent, self._lock = "", threading.Lock()

    def text(self, period: str = "this_week") -> str:
        try:
            return "\n".join(self._lines(period))
        except Exception as error:
            log.warning("usage letter not written: %s", type(error).__name__)
            return f"Chưa dựng được báo cáo token: {type(error).__name__}."

    def _lines(self, period: str) -> list[str]:
        report = self.reports.summary(period)
        kpi, (cash, worth) = report["kpi"], split_money(report)
        lines = [f"BÁO CÁO TOKEN - {PERIOD_NAMES[period][0].lower()}",
                 f"Tổng {tokens_in_words(kpi['tokens'], _vi)} token qua {kpi['turns']} lượt."]
        change = kpi["delta_pct"]
        if change is not None:
            lines.append(f"So kỳ trước {'tăng' if change >= 0 else 'giảm'} {abs(change):.0f}%.")
        lines.append(f"Tiền mặt thật: {dollars(cash)}."
                     + (f" Quy theo giá API thì phần gói thuê bao đáng ${worth:,.0f}." if worth else ""))
        budget = self.money.budget_state(period)
        if budget["co"]:
            lines.append(f"Ngân sách tháng: đã dùng {dollars(budget['da_tieu'])} trên {dollars(budget['tran'])}.")
        try:
            saved = self.money.savings(period)
        except Exception:
            saved = {}
        if saved.get("token"):
            lines.append(f"Chế độ tiết kiệm tránh được {tokens_in_words(saved['token'], _vi)} token "
                         f"({saved['phan_tram']}% mỗi lượt).")
        for title, rows in (("Model ngốn nhất", report["by_model"]), ("Nơi ngốn nhất", report["by_project"])):
            if rows:
                lines.append(f"{title}: {rows[0]['key']} ({tokens_in_words(rows[0]['tokens'], _vi)}).")
        nightly = sum(row["tokens"] for row in report["by_activity"] if row["key"] == "background")
        if nightly:
            lines.append(f"Việc chạy nền chiếm {nightly / kpi['tokens'] * 100:.0f}% token.")
        return lines + [f"- {item['title']}: {item['detail']}" for item in self.reports.insights(period, pick=_vi)[:2]]

    def send_if_due(self) -> bool:
        """Last week's report on Monday from 8:00, once a week, restarts included."""
        with self._lock:
            to, now = self.money.settings()["bao_cao_tuan"], self.host.now()
            if not to or now.weekday() != 0 or now.hour < 8:
                return False
            year, week, _ = now.isocalendar()
            mark = f"tuan-{year}-{week}"
            if self._sent == mark or self.money.marks.has_this_month(now.date(), mark, f"tuan-{year}-{week:02d}"):
                return False
            self._scan()
            if not self.money.send(self.text("last_week"), "info", None if to == "auto" else to):
                return False
            self._sent = mark
            self.money.marks.add(BUDGET, "", mark, "Đã gửi báo cáo token tuần")
            return True
