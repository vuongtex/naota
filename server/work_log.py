"""Ledger of finished background runs: one JSON line per reminder or page-watch run.

File: <brain>/Naota/work-log.jsonl, lines {"ts", "kind", "ref", "title", "status", "seconds", "mode"?}.
Loading this module does nothing; every function takes the brain folder.
"""
from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Iterator, NamedTuple

log = logging.getLogger("naota.work_log")

LOG_NAME = "work-log.jsonl"
TOTALS_NAME = "work-log.totals.json"
KEEP_BYTES = 60 * 1024 * 1024  # the longest period (401 days) and the one before it stay readable after a cut, see quyet-dinh.md
MAX_BYTES = 90 * 1024 * 1024   # one more longest period of room, so a busy shop meets a cut at most once in it
KINDS = ("reminder", "watch")
STATUSES = ("ok", "fail", "retry", "stopped")
MODES = ("notify", "task", "script")
ROLLED = ("reminder", "notify", "watch")

_lock = threading.Lock()
_cache: dict[str, tuple[int, int, list]] = {}  # log path -> (inode, bytes parsed, rows)


class Run(NamedTuple):
    ts: float
    kind: str
    ref: str
    title: str
    status: str
    seconds: float
    mode: str

    @property
    def stat_kind(self) -> str:
        """Kind as the stats page names it: a notify-only reminder is its own kind."""
        if self.kind == "watch":
            return "watch"
        return "notify" if self.mode == "notify" else "reminder"


def log_path(brain_dir) -> Path:
    return Path(brain_dir) / "Naota" / LOG_NAME


def _number(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def record(brain_dir, kind, ref, title, status, seconds=None, mode=None, *, ts=None,
           max_bytes: int = MAX_BYTES, keep_bytes: int = KEEP_BYTES) -> bool:
    """Append one finished run. Never raises: a full disk must not break the job that calls us."""
    try:
        if kind not in KINDS or status not in STATUSES or (mode is not None and mode not in MODES):
            raise ValueError(f"not a ledger value: {kind!r} {status!r} {mode!r}")
        row = {"ts": round(float(time.time() if ts is None else ts), 6), "kind": kind,
               "ref": str(ref or ""), "title": str(title or ""), "status": status,
               "seconds": round(max(0.0, _number(seconds) or 0.0), 2)}
        if mode:
            row["mode"] = mode
        data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
        path = log_path(brain_dir)
        with _lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "a+b") as f:
                size = f.seek(0, os.SEEK_END)
                if size:
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":  # a power cut left half a line: close it so ours stays whole
                        data = b"\n" + data
                    f.seek(0, os.SEEK_END)
                f.write(data)
            if size + len(data) > max_bytes:
                try:
                    _trim(path, keep_bytes)
                except Exception:  # the line is already safe; trimming can wait for the next run
                    log.warning("work log: could not trim %s", path, exc_info=True)
        return True
    except Exception:
        log.warning("work log: could not record %s %s", kind, ref, exc_info=True)
        return False


def read(brain_dir, start: float | None = None, end: float | None = None) -> list[Run]:
    """Runs with start <= ts < end, in the order written. A missing or unreadable log reads as empty."""
    path = log_path(brain_dir)
    try:
        with _lock:
            rows = _load(path)
            if start is None and end is None:
                return list(rows)
            lo = -math.inf if start is None else start
            hi = math.inf if end is None else end
            return [r for r in rows if lo <= r.ts < hi]
    except FileNotFoundError:
        return []
    except Exception:
        log.warning("work log: could not read %s", path, exc_info=True)
        return []


def read_totals(brain_dir) -> dict:
    """What trimming has dropped so far: {"since", "upto", "ok": {kind: finished runs}}."""
    return _totals(log_path(brain_dir))


def _load(path: Path) -> list[Run]:
    """Parse only what was appended since the last call, so a log of many years stays cheap."""
    stat = os.stat(path)
    inode, parsed, rows = _cache.get(str(path), (None, 0, []))
    if inode != stat.st_ino or stat.st_size < parsed:  # the file was swapped by a trim
        parsed, rows = 0, []
    if stat.st_size > parsed:
        with open(path, "rb") as f:
            f.seek(parsed)
            chunk = f.read()
        whole = chunk.rfind(b"\n") + 1  # a line still being written waits for the next read
        rows.extend(_parse(chunk[:whole]))
        parsed += whole
    _cache[str(path)] = (stat.st_ino, parsed, rows)
    return rows


def _parse(data: bytes) -> Iterator[Run]:
    for line in data.splitlines():
        try:
            d = json.loads(line)
            ts = d["ts"]
            if isinstance(ts, str):  # tolerate a clock written as text
                ts = datetime.fromisoformat(ts).timestamp()
            ts = _number(ts)
            if ts is None or d["kind"] not in KINDS or d["status"] not in STATUSES:
                continue
            yield Run(ts, d["kind"], str(d.get("ref") or ""), str(d.get("title") or ""), d["status"],
                      _number(d.get("seconds")) or 0.0, str(d.get("mode") or ""))
        except Exception:  # one damaged line costs only itself
            continue


def _totals(path: Path) -> dict:
    try:
        raw = json.loads(path.with_name(TOTALS_NAME).read_text("utf-8"))
        return {"since": float(raw["since"]), "upto": float(raw["upto"]),
                "ok": {k: int(raw["ok"].get(k, 0)) for k in ROLLED}}
    except FileNotFoundError:
        pass
    except Exception:
        log.warning("work log: totals file unreadable, starting from zero", exc_info=True)
    return {"since": 0.0, "upto": 0.0, "ok": dict.fromkeys(ROLLED, 0)}


def _trim(path: Path, keep_bytes: int) -> None:
    """Drop the oldest lines.

    Totals are saved first, then the shorter log replaces the old one in a single rename.
    A power cut in between leaves the old log whole, and the "upto" mark stops its old
    lines from being added to the totals twice.
    """
    data = path.read_bytes()
    cut = data.find(b"\n", max(0, len(data) - keep_bytes)) + 1
    if not 0 < cut < len(data):
        return
    totals = _totals(path)
    dropped = [r for r in _parse(data[:cut]) if r.ts > totals["upto"]]
    if dropped:
        for run in dropped:
            if run.status == "ok":
                totals["ok"][run.stat_kind] += 1
        totals["since"] = totals["since"] or min(r.ts for r in dropped)
        totals["upto"] = max(r.ts for r in dropped)
        _swap(path.with_name(TOTALS_NAME), json.dumps(totals).encode("utf-8"))
    _swap(path, data[cut:])
    _cache.pop(str(path), None)


def _swap(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
