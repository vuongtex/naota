"""Notes of what the owner changed and when: saving level, model, budget."""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import date

from usage_common import UsageHost, is_day, load_object

log = logging.getLogger("naota.usage")

LEVEL, MODEL, BUDGET = "muc", "model", "ngan_sach"
NEWEST_READ = 2000
_CUT = {"loai": 20, "tu": 80, "den": 80, "nhan": 120}
_BLOCK = 65536


class UsageMarks:
    def __init__(self, host: UsageHost):
        self.host = host
        self.path = host.state_dir / "usage-marks.jsonl"
        self._lock = threading.Lock()

    def add(self, kind: str, before="", after="", label="") -> bool:
        """Append a mark. Never raises: the change itself has already happened."""
        try:
            texts = {name: str("" if value is None else value)[:_CUT[name]] for name, value in
                     (("loai", kind), ("tu", before), ("den", after), ("nhan", label))}
            row = {"ts": self.host.clock(), "day": self.host.today().isoformat(), **texts}
            line = json.dumps(row, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with open(self.path, "ab") as file:
                    file.write(line)
            return True
        except Exception as error:
            log.warning("usage mark not written: %s", type(error).__name__)
            return False

    def read(self, start: str = "", end: str = "", kind: str = "") -> list[dict]:
        """Marks between two days, oldest first, from the newest 2,000."""
        found = []
        for line in self._newest_lines():
            row = load_object(line)
            if is_day(row.get("day")) and (not start or row["day"] >= start) and (not end or row["day"] <= end) \
                    and (not kind or row.get("loai") == kind):
                found.append({**{name: str(row.get(name) or "") for name in _CUT}, "ts": row.get("ts"),
                              "day": row["day"]})
        return found

    def _newest_lines(self) -> list[bytes]:
        """Read backwards, so a file many years long costs no more than a short one."""
        try:
            with open(self.path, "rb") as file:
                position, tail = file.seek(0, os.SEEK_END), b""
                while position and tail.count(b"\n") <= NEWEST_READ:
                    step = min(_BLOCK, position)
                    position -= step
                    file.seek(position)
                    tail = file.read(step) + tail
        except OSError:
            return []
        return tail.split(b"\n")[-NEWEST_READ - 1:]

    def has_this_month(self, today: date, *values: str) -> bool:
        """Whether a budget mark with one of these `den` values exists in today's calendar month."""
        return any(mark["den"] in values
                   for mark in self.read(today.replace(day=1).isoformat(), today.isoformat(), BUDGET))
