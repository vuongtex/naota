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
import zlib
from array import array
from contextlib import suppress
from datetime import date, datetime, timedelta, timezone, tzinfo
from heapq import nsmallest
from pathlib import Path
from typing import Iterable, Iterator, NamedTuple

log = logging.getLogger("naota.work_log")

LOG_NAME = "work-log.jsonl"
TOTALS_NAME = "work-log.totals.json"
KEEP_BYTES = 60 * 1024 * 1024  # the longest period (401 days) and the one before it stay readable after a cut, see quyet-dinh.md
MAX_BYTES = 90 * 1024 * 1024   # one more longest period of room, so a busy shop meets a cut at most once in it
KINDS = ("reminder", "watch")
STATUSES = ("ok", "fail", "retry", "stopped")
MODES = ("notify", "task", "script")
ROLLED = ("reminder", "notify", "watch")

OFFICE_DAYS = 30       # contract lengths printed on the Office page
OFFICE_LATEST = 30
OFFICE_DAY_ROWS = 400
BLOCK = 800            # rows per time block: about the square root of a full ledger's row count
PIECE = 64 * 1024      # bytes read at a time, measured in quyet-dinh.md
SETTLE_TRIES = 3       # another program may be rewriting the file right while we read it
STAT_KINDS = ROLLED    # a row's code is the place here times len(STATUSES), plus the place of its status
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
TS_MIN = (datetime(1, 1, 3, tzinfo=timezone.utc) - EPOCH).total_seconds()  # outside these a clock has no calendar day
TS_MAX = (datetime(9999, 12, 30, tzinfo=timezone.utc) - EPOCH).total_seconds()
DAY = 86400

_ledgers: dict[str, "_Ledger"] = {}  # log path -> its locks and its index
_ledgers_lock = threading.Lock()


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
        ledger = _ledger(brain_dir)
        size = ledger.append(data)
        if size > max_bytes:
            try:
                ledger.trim(keep_bytes)
            except Exception:  # the line is already safe; trimming can wait for the next run
                log.warning("work log: could not trim %s", ledger.path, exc_info=True)
        return True
    except Exception:
        log.warning("work log: could not record %s %s", kind, ref, exc_info=True)
        return False


def read(brain_dir, start: float | None = None, end: float | None = None) -> list[Run]:
    """Runs with start <= ts < end, in the order written. A missing or unreadable log reads as empty."""
    lo = -math.inf if start is None else start
    hi = math.inf if end is None else end
    return _ask(brain_dir, lambda index: index.runs(lo, hi), [])


def read_totals(brain_dir) -> dict:
    """What trimming has dropped so far: {"since", "upto", "ok": {kind: finished runs}}."""
    totals = _totals(log_path(brain_dir))
    return {key: totals[key] for key in ("since", "upto", "ok")}


class Tally(NamedTuple):
    """The ledger's share of the stats page, already added up."""
    since: float      # the trimmed stretch, 0.0 when nothing was trimmed
    upto: float
    life: dict        # stat kind -> finished runs ever, trimmed ones included
    refs: set         # every reminder id the ledger still names
    ok_days: dict     # day -> {stat kind: finished runs}
    groups: list      # ("r:<reminder id>" or "", stat kind, status, runs) inside the period
    hours: list       # finished runs inside the period per hour of the owner's clock
    seconds: array    # run time of each finished run inside the period that recorded one


def tally(brain_dir, start: float, end: float, first: date, last: date, zone: tzinfo) -> Tally:
    """Add up runs with start <= ts < end by the owner's days; the period is first..last, both included."""
    path = log_path(brain_dir)
    # Totals are read under the same lock as the rows: a trim changes both together.
    done = _ask(brain_dir, lambda index: index.tally(_totals(path), start, end, first, last, zone), None)
    if done is None:
        totals = _totals(path)
        done = Tally(totals["since"], totals["upto"], totals["ok"], set(), {}, [], [0] * 24, array("d"))
    return done


def office_view(brain_dir, zone: tzinfo, day, refs: Iterable[str] = ()) -> dict:
    """Everything the Office page draws from the ledger, all four parts from one state of the file.

    `day` is a date or "YYYY-MM-DD"; a day that does not exist simply has no runs. Returns
    {"refs": {ref: {"last": {"ts", "status"} | None, "runs", "ok", "fail"}}, "days": ["YYYY-MM-DD"],
     "latest": [{"ts", "ref", "title", "status"}], "day_runs": [same]}.
    """
    if not isinstance(day, date):
        try:
            day = datetime.strptime(str(day), "%Y-%m-%d").date()
        except ValueError:
            day = None
    wanted = {str(ref): {"last": None, "runs": 0, "ok": 0, "fail": 0} for ref in refs}
    empty = {"refs": wanted, "days": [], "latest": [], "day_runs": []}
    return _ask(brain_dir, lambda index: index.office(zone, day, wanted), empty)


def _ledger(brain_dir) -> "_Ledger":
    path = log_path(brain_dir)
    with _ledgers_lock:
        return _ledgers.setdefault(str(path), _Ledger(path))


def _ask(brain_dir, question, default):
    """Answer from the file as it is on disk now; one question at a time per brain, others never wait."""
    ledger = _ledger(brain_dir)
    try:
        with ledger.reading:
            return question(ledger.fresh_index())
    except FileNotFoundError:
        return default
    except Exception:
        log.warning("work log: could not read %s", ledger.path, exc_info=True)
        return default


def _mark(path: Path) -> tuple | None:
    """What tells one state of the file from another; None when there is no file."""
    try:
        stat = os.stat(path)
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


class _Ledger:
    """One brain's log file. `reading` guards the index, `writing` the file; take them in that order."""

    def __init__(self, path: Path):
        self.path = path
        self.reading, self.writing, self.trimming = threading.Lock(), threading.Lock(), threading.Lock()
        self.index: _Index | None = None
        self.known: dict[str, tuple] = {}  # who -> latest mark reached from theirs by our own appends only

    def append(self, data: bytes) -> int:
        """Add whole lines, return the new size. Waits for no reader."""
        with self.writing:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            before = _mark(self.path)
            with open(self.path, "a+b") as f:
                size = f.seek(0, os.SEEK_END)
                if size:
                    f.seek(-1, os.SEEK_END)
                    if f.read(1) != b"\n":  # a power cut left half a line: close it so ours stays whole
                        data = b"\n" + data
                    f.seek(0, os.SEEK_END)
                f.write(data)
            after = _mark(self.path)
            for who, mark in self.known.items():
                if mark == before:
                    self.known[who] = after
        return size + len(data)

    def fresh_index(self) -> "_Index":
        """The index of what is on disk now. Call with `reading` held."""
        try:
            for _ in range(SETTLE_TRIES):
                with self.writing:
                    now = _mark(self.path)
                    if now is None:
                        raise FileNotFoundError(self.path)
                    only_grew = self.known.get("index") == now
                    self.known["index"] = now
                if self.index and self.index.mark == now:
                    break
                with open(self.path, "rb") as f:
                    if self.index and not only_grew and not self.index.matches(f, now[1]):
                        self.index = None  # not the file we read: a restored copy, or lines rewritten in place
                    self.index = self.index or _Index()
                    self.index.extend(f, now[1])
                self.index.mark = now
                with self.writing:
                    if _mark(self.path) == self.known["index"]:
                        break
            return self.index
        except BaseException:  # a half-read index must not answer the next question
            self.index = None
            self.known.pop("index", None)
            raise

    def trim(self, keep_bytes: int) -> None:
        """Drop the oldest lines.

        The kept part is copied while other runs may still be recorded. Then, with everyone out,
        totals are saved first and the shorter log replaces the old one in a single rename. A power
        cut in between leaves the old log whole, and the marks saved with the totals tell which of
        its lines are already counted there.
        """
        if not self.trimming.acquire(blocking=False):
            return  # another run is already at it
        new = self.path.with_name(self.path.name + ".tmp")
        try:
            with self.writing:
                self.known["trim"] = _mark(self.path)
            with open(self.path, "rb") as f, open(new, "wb") as out:
                size = self.known["trim"][1]
                f.seek(max(0, size - keep_bytes))
                f.readline()
                cut = f.tell()
                if not 0 < cut < size:
                    return
                totals = _drop(f, cut, _totals(self.path))
                copied = _copy(f, out, cut, size)
                out.flush()
                os.fsync(out.fileno())  # the long wait for the disk happens before anyone is held up
                with self.reading, self.writing:
                    now = _mark(self.path)
                    if now != self.known["trim"]:
                        return  # another program touched the log: leave it, the next run tries again
                    _copy(f, out, copied, now[1])
                    out.flush()
                    os.fsync(out.fileno())
                    f.close()  # Windows cannot rename an open file, nor over one
                    out.close()
                    self.index = None
                    _swap(self.path.with_name(TOTALS_NAME), json.dumps(totals).encode("utf-8"))
                    os.replace(new, self.path)
        finally:
            with suppress(OSError):
                new.unlink(missing_ok=True)
            self.trimming.release()


class _Index:
    """Every run of one log as a few packed columns (21 bytes a run) in the order written."""

    def __init__(self):
        self.mark: tuple | None = None
        self.size = self.crc = 0        # bytes taken in so far, and their checksum
        self.head: int | None = None    # checksum of the first line: which file this is
        self.ts, self.seconds, self.label, self.code = array("d"), array("d"), array("I"), bytearray()
        self.lows, self.highs = array("d"), array("d")  # per block; low is -inf when a clock in it is unusable
        self.labels: list[tuple] = []   # (ref, title, mode)
        self.label_ids: dict[tuple, int] = {}
        self.last: dict[str, int] = {}  # ref -> its row written last
        self.reminders: set[str] = set()

    def matches(self, f, size: int) -> bool:
        """Does the file still begin with exactly the bytes taken in before?"""
        if size < self.size:
            return False
        crc, left = 0, self.size
        f.seek(0)
        while left and (data := f.read(min(PIECE, left))):
            crc, left = zlib.crc32(data, crc), left - len(data)
        return not left and crc == self.crc

    def extend(self, f, stop: int) -> None:
        """Take in the whole lines up to byte `stop`; a line still being written waits for the next question."""
        ts, seconds, label, code, last, ids = self.ts, self.seconds, self.label, self.code, self.last, self.label_ids
        for data in _pieces(f, self.size, stop):
            if self.head is None:
                self.head = _line_mark(data)
            self.size += len(data)
            self.crc = zlib.crc32(data, self.crc)
            row = first = len(ts)
            for run in _parse(data):
                at, kind, ref, title, status, spent, mode = run
                name = ref, title, mode
                num = ids.get(name)
                if num is None:
                    num = ids[name] = len(ids)
                    self.labels.append(name)
                ts.append(at)
                seconds.append(spent)
                label.append(num)
                code.append(CODES[kind, mode == "notify", status])
                if kind == "reminder":
                    self.reminders.add(ref)
                if TS_MIN <= at <= TS_MAX:
                    last[ref] = row
                row += 1
            for block in range(first // BLOCK, (row + BLOCK - 1) // BLOCK):
                part = ts[block * BLOCK:(block + 1) * BLOCK]
                low, high = min(part), max(part)
                if low < TS_MIN or high > TS_MAX:
                    low, high = -math.inf, max((t for t in part if TS_MIN <= t <= TS_MAX), default=-math.inf)
                self.lows[block:block + 1] = array("d", (low,))
                self.highs[block:block + 1] = array("d", (high,))

    def blocks(self, lo: float, hi: float) -> Iterator[tuple[int, int]]:
        """Row spans that may hold a run with lo <= ts < hi."""
        for block, (low, high) in enumerate(zip(self.lows, self.highs)):
            if low < hi and (high >= lo or low == -math.inf):
                yield block * BLOCK, (block + 1) * BLOCK

    def runs(self, lo: float, hi: float) -> list[Run]:
        out = []
        for start, stop in self.blocks(lo, hi):
            for row, at in enumerate(self.ts[start:stop], start):
                if lo <= at < hi:
                    ref, title, mode = self.labels[self.label[row]]
                    kind, status = divmod(self.code[row], len(STATUSES))
                    out.append(Run(at, "watch" if STAT_KINDS[kind] == "watch" else "reminder", ref, title,
                                   STATUSES[status], self.seconds[row], mode))
        return out

    def tally(self, totals: dict, start: float, end: float, first: date, last: date, zone: tzinfo) -> Tally:
        ok_days: dict[date, dict] = {}
        groups: dict[int, int] = {}  # label and code in one number -> runs
        hours, seconds = [0] * 24, array("d")
        width, stopped, ok = len(CODE_NAMES), STATUSES.index("stopped"), STATUSES.index("ok")
        lo = hi = 0.0
        day, hour, inside, per = None, 0, False, {}
        for a, b in self.blocks(start, end):
            for at, code, num, spent in zip(self.ts[a:b], self.code[a:b], self.label[a:b], self.seconds[a:b]):
                if not start <= at < end:
                    continue
                if not lo <= at < hi:  # rows come nearly in order, so the clock is asked about once an hour
                    lo, hi, day, hour = _hour_slot(at, zone)
                    inside = first <= day <= last
                    per = ok_days.setdefault(day, {})
                status = code % 4  # len(STATUSES), spelled out: this line runs for every run
                if status == stopped:
                    continue  # the owner stopped it: not a result of Naota's
                if inside:
                    key = num * width + code
                    groups[key] = groups.get(key, 0) + 1
                if status == ok:
                    per[code] = per.get(code, 0) + 1
                    if inside:
                        hours[hour] += 1
                        if spent > 0:
                            seconds.append(spent)
        named = []
        for key, n in groups.items():
            num, code = divmod(key, width)
            kind, status = CODE_NAMES[code]
            named.append(("" if kind == "watch" else "r:" + self.labels[num][0], kind, status, n))
        days = {d: {CODE_NAMES[code][0]: n for code, n in per.items()} for d, per in ok_days.items() if per}
        return Tally(totals["since"], totals["upto"], self._life(totals), set(self.reminders), days, named, hours, seconds)

    def _life(self, totals: dict) -> dict:
        """Finished runs ever: the trimmed ones plus every row the totals do not hold yet."""
        life = dict(totals["ok"])
        skip, floor = _counted(totals, self.head)
        for block in range(skip // BLOCK, len(self.lows)):
            rows = slice(max(skip, block * BLOCK), (block + 1) * BLOCK)
            codes = self.code[rows]
            if self.lows[block] <= floor:
                codes = bytes(c for c, at in zip(codes, self.ts[rows]) if at > floor)
            for code, (kind, status) in enumerate(CODE_NAMES):
                if status == "ok":
                    life[kind] += codes.count(code)
        return life

    def office(self, zone: tzinfo, day: date | None, wanted: dict) -> dict:
        for ref, about in wanted.items():
            row = self.last.get(ref)
            if row is not None:
                about["last"] = {"ts": self.ts[row], "status": STATUSES[self.code[row] % len(STATUSES)]}
        rows = self._rows_of_day(zone, day) if day else array("I")
        for row in rows:
            about = wanted.get(self.labels[self.label[row]][0])
            if about:
                about["runs"] += 1
                status = STATUSES[self.code[row] % len(STATUSES)]
                if status in ("ok", "fail"):
                    about[status] += 1
        early = nsmallest(OFFICE_DAY_ROWS, rows, key=lambda row: (self.ts[row], row))
        return {"refs": wanted, "days": self._recent_days(zone), "latest": self._show(self._newest()),
                "day_runs": self._show(early)}

    def _show(self, rows: Iterable[int]) -> list[dict]:
        out = []
        for row in rows:
            ref, title, _ = self.labels[self.label[row]]
            out.append({"ts": self.ts[row], "ref": ref, "title": title,
                        "status": STATUSES[self.code[row] % len(STATUSES)]})
        return out

    def _rows_of_day(self, zone: tzinfo, day: date) -> array:
        """No zone is a whole day off, so look one day to each side and let the zone decide."""
        midnight = (day.toordinal() - EPOCH.toordinal()) * DAY
        start, end = max(TS_MIN, midnight - DAY), min(TS_MAX, midnight + 2 * DAY)
        rows, lo, hi, that_day = array("I"), 0.0, 0.0, None
        for a, b in self.blocks(start, end):
            for row, at in enumerate(self.ts[a:b], a):
                if start <= at < end:
                    if not lo <= at < hi:
                        lo, hi, that_day, _ = _hour_slot(at, zone)
                    if that_day == day:
                        rows.append(row)
        return rows

    def _newest(self) -> list[int]:
        """The newest rows by clock; of two with the same clock, the one written first."""
        best: list[int] = []
        for block in sorted(range(len(self.highs)), key=lambda b: (-self.highs[b], b)):
            start, high = block * BLOCK, self.highs[block]
            if high == -math.inf or (len(best) == OFFICE_LATEST and (-high, start) > (-self.ts[best[-1]], best[-1])):
                break
            fresh = (row for row, at in enumerate(self.ts[start:start + BLOCK], start) if TS_MIN <= at <= TS_MAX)
            best = nsmallest(OFFICE_LATEST, [*best, *fresh], key=lambda row: (-self.ts[row], row))
        return best

    def _recent_days(self, zone: tzinfo) -> list[str]:
        """Step from the newest run to the newest one before that day, and so on."""
        days, below = [], math.inf
        while len(days) < OFFICE_DAYS:
            at = -math.inf
            for block in range(len(self.highs) - 1, -1, -1):
                if self.highs[block] <= at or self.lows[block] >= below:
                    continue
                if self.highs[block] < below:
                    at = self.highs[block]
                else:
                    part = self.ts[block * BLOCK:(block + 1) * BLOCK]
                    at = max(at, max((t for t in part if TS_MIN <= t < below), default=at))
            if at == -math.inf:
                break
            day = _local(at, zone).date()
            if day.isoformat() not in days:
                days.append(day.isoformat())
            below = min(at, datetime(day.year, day.month, day.day, tzinfo=zone).timestamp())
        return days


CODE_NAMES = [(kind, status) for kind in STAT_KINDS for status in STATUSES]
CODES = {(kind, notify, status): CODE_NAMES.index((kind if kind == "watch" or not notify else "notify", status))
         for kind in KINDS for notify in (False, True) for status in STATUSES}


def _local(ts: float, zone: tzinfo) -> datetime:
    return (EPOCH + timedelta(seconds=ts)).astimezone(zone)  # unlike fromtimestamp, the same on every system


def _hour_slot(ts: float, zone: tzinfo) -> tuple[float, float, date, int]:
    """(from, to, day, hour): every clock in from <= t < to shows this day and hour in the zone."""
    moment = _local(ts, zone)
    lo = round(ts - moment.minute * 60 - moment.second - moment.microsecond / 1e6)
    if not moment.utcoffset() == _local(lo, zone).utcoffset() == _local(lo + 3599, zone).utcoffset():
        return ts, ts, moment.date(), moment.hour  # the clocks change around here: good for this run only
    return lo, lo + 3600 - 1e-6, moment.date(), moment.hour  # the last microsecond may round into the next hour


def _pieces(f, start: int, stop: int) -> Iterator[bytes]:
    """Bytes start..stop in moderate pieces that end on a line end; an unfinished last line is left out."""
    f.seek(start)
    rest = b""
    while start < stop and (data := f.read(min(PIECE, stop - start))):
        start += len(data)
        whole = data.rfind(b"\n") + 1
        if whole:
            yield rest + data[:whole]
            rest = b""
        rest += data[whole:]


def _copy(f, out, start: int, stop: int) -> int:
    f.seek(start)
    while start < stop and (data := f.read(min(PIECE, stop - start))):
        out.write(data)
        start += len(data)
    return start


def _line_mark(data: bytes) -> int:
    return zlib.crc32(data[:data.find(b"\n") + 1])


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
    """The totals file. next, prev and rows are None or 0 in files from before they were kept."""
    try:
        raw = json.loads(path.with_name(TOTALS_NAME).read_text("utf-8"))
        return {"since": float(raw["since"]), "upto": float(raw["upto"]),
                "ok": {k: int(raw["ok"].get(k, 0)) for k in ROLLED},
                "next": raw.get("next"), "prev": raw.get("prev"), "rows": int(raw.get("rows") or 0)}
    except FileNotFoundError:
        pass
    except Exception:
        log.warning("work log: totals file unreadable, starting from zero", exc_info=True)
    return {"since": 0.0, "upto": 0.0, "ok": dict.fromkeys(ROLLED, 0), "next": None, "prev": None, "rows": 0}


def _counted(totals: dict, head: int | None) -> tuple[int, float]:
    """(rows, clock): the first `rows` runs of the log and those up to `clock` are in the totals already."""
    if head is not None and head == totals["next"]:
        return 0, 0.0  # the log the last trim left behind
    if head is not None and head == totals["prev"]:
        return totals["rows"], 0.0  # the log from before it: the power went between the two renames
    return 0, totals["upto"]


def _drop(f, cut: int, totals: dict) -> dict:
    """New totals once the bytes before `cut` are gone."""
    f.seek(0)
    head = _line_mark(f.readline())
    skip, floor = _counted(totals, head)
    ok, rows, since, upto = dict(totals["ok"]), 0, totals["since"], totals["upto"]
    for data in _pieces(f, 0, cut):
        for run in _parse(data):
            rows += 1
            if rows <= skip or run.ts <= floor:
                continue
            ok[run.stat_kind] += run.status == "ok"
            if run.ts <= TS_MAX:
                since, upto = min(since or run.ts, run.ts), max(upto, run.ts)
    f.seek(cut)
    return {"since": since, "upto": upto, "ok": ok, "next": _line_mark(f.readline()), "prev": head, "rows": rows}


def _swap(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
