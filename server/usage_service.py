"""Puts the usage group together for the app."""
from __future__ import annotations

from usage_ledger import TurnLedger
from usage_common import UsageHost
from usage_letter import UsageLetter
from usage_marks import UsageMarks
from usage_money import UsageMoney
from usage_pricing import PriceTable
from usage_reports import UsageReports
from usage_runs import RunLookup
from usage_scan import UsageScanner
from usage_db import UsageStore


class UsageService:
    """Creating it touches no disk. Every method may be called from any thread."""

    def __init__(self, host: UsageHost):
        self.host = host
        self.prices = PriceTable(host.pricing_file)
        self.store = UsageStore(host.state_dir)
        self.scanner = UsageScanner(host, self.store)
        self.reports = UsageReports(host, self.store, self.prices)
        self.runs = RunLookup(host, self.store)
        self.ledger = TurnLedger(host, self.prices)
        self.marks = UsageMarks(host)
        self.money = UsageMoney(host, self.reports, self.marks, self.scanner.refresh)
        self.letter = UsageLetter(self.money, self.scanner.refresh)

    def close(self) -> None:
        self.store.close()
