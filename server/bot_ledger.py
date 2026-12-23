"""The turn log of each bot: one JSON line per turn, bounded, readable by the owner."""
import json
import os
import re
import threading
import time
from pathlib import Path

from bot_marks import same_question
from bot_profile import safe_id
from bot_text import as_list, as_number, as_text, log

KEEP = 2000
TRIM_AT = 2500
GAP_LIMIT = 30
_TEXTS = {"chat_id": 200, "chat_type": 40, "user_name": 80, "hoi": 2000, "dap": 2000,
          "loi": 500, "muc_quyen": 40, "canh_bao": 500, "bo_qua": 40}
_FLAGS = ("co_tai_lieu", "chuyen_nguoi", "bi")
_ORDER = ("ts", "chat_id", "chat_type", "user_name", "hoi", "dap", "loi", "co_tai_lieu",
          "nguon", "chuyen_nguoi", "bi", "muc_quyen", "canh_bao", "bo_qua")
# Skipped turns in which the AI did run, so they tell whether the bot is healthy.
_RAN = {"bot_bao_chu", "bot_tu_im", "bot_private_reply_only", "bot_reacted_only",
        "taken_over_while_waiting", "khach_nhan_them"}


def _shape(raw):
    """A row as readers expect it; old rows miss fields, keep fields we do not know."""
    row = {name: as_text(raw.get(name)) for name in _TEXTS}
    row.update({name: bool(raw.get(name)) for name in _FLAGS})
    row["ts"] = as_number(raw.get("ts"))
    row["nguon"] = [as_text(x) for x in as_list(raw.get("nguon"))]
    row["muc_quyen"] = row["muc_quyen"] or "suggest"
    return {**raw, **{name: row[name] for name in _ORDER}}


def _parse(line):
    try:
        raw = json.loads(line.decode("utf-8-sig"))
    except (ValueError, RecursionError):
        return None
    return raw if isinstance(raw, dict) else None


class TurnLog:
    """exists(bot_id) keeps a late turn from bringing back the log of a deleted bot."""

    def __init__(self, data_dir, exists=None, clock=time.time):
        self.folder = Path(data_dir) / "chatbot-logs"
        self._exists, self._clock = exists, clock
        self._lock = threading.RLock()
        self._counts = {}

    def path(self, bot_id):
        name = safe_id(bot_id)
        return self.folder / f"{name}.jsonl" if name else None

    # Writing

    def record(self, bot_id, **turn):
        """Append one turn. False when it could not be written; never raises."""
        try:
            path = self.path(bot_id)
            if path is None or (self._exists is not None and not self._exists(bot_id)):
                return False
            row = {name: as_text(turn.get(name))[:limit] for name, limit in _TEXTS.items()}
            row.update({name: bool(turn.get(name)) for name in _FLAGS})
            row["ts"] = as_number(turn.get("ts")) or as_number(self._clock())
            row["nguon"] = [as_text(x)[:200] for x in as_list(turn.get("nguon"))[:8]]
            line = json.dumps({name: row[name] for name in _ORDER}, ensure_ascii=False)
            with self._lock:
                self._append(path, line.encode("utf-8", "replace") + b"\n")
            return True
        except Exception as exc:
            log.warning("bot log: write failed: %s", type(exc).__name__)
            return False

    def _append(self, path, line):
        count = self._counts.pop(path.name, None)  # back at the end: a failed write is checked again
        if count is None:
            path.parent.mkdir(parents=True, exist_ok=True)
            old = path.read_bytes() if path.exists() else b""
            count = sum(1 for x in old.split(b"\n") if x.strip())
            if old and not old.endswith(b"\n"):  # a power cut left half a line
                line = b"\n" + line
        with open(path, "ab") as handle:  # never read here: antivirus makes that slow
            handle.write(line)
        count += 1
        if count > TRIM_AT:
            try:
                self._replace(path, self._lines(path)[-KEEP:])
                count = KEEP
            except OSError:  # another program holds the file: try again later
                count = KEEP
        self._counts[path.name] = count

    @staticmethod
    def _replace(path, lines):
        temp = path.with_suffix(".jsonl.tmp")
        with open(temp, "wb") as handle:
            handle.write(b"".join(line + b"\n" for line in lines))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)

    @staticmethod
    def _lines(path):
        try:
            return [line for line in path.read_bytes().split(b"\n") if line.strip()]
        except OSError:
            return []

    def drop(self, bot_id):
        path = self.path(bot_id)
        if path is None:
            return
        with self._lock:
            self._counts.pop(path.name, None)
            for target in (path, path.with_suffix(".jsonl.tmp")):
                try:
                    target.unlink()
                except OSError:
                    pass

    def forget_chat(self, bot_id, chat_id):
        """Remove every row of one chat, return how many. Broken lines stay."""
        path, chat_id = self.path(bot_id), as_text(chat_id).strip()
        if path is None or not chat_id:
            return 0
        with self._lock:
            lines = self._lines(path)
            kept = [x for x in lines if as_text((_parse(x) or {}).get("chat_id")) != chat_id]
            if len(kept) < len(lines):
                self._replace(path, kept)
                self._counts[path.name] = len(kept)
            return len(lines) - len(kept)

    # Reading

    def rows(self, bot_id):
        """Every readable row, in the order it was written."""
        path = self.path(bot_id)
        if path is None:
            return []
        with self._lock:
            lines = self._lines(path)
        return [_shape(raw) for raw in map(_parse, lines) if raw is not None]

    def report(self, bot_id, limit=50):
        rows = self.rows(bot_id)
        limit = max(1, min(500, limit))
        return {"turns": rows[::-1][:limit], "gaps": self._gaps(rows), "tom_tat": self._summary(rows)}

    @staticmethod
    def _gaps(rows):
        """What the bot does not know yet, most asked first."""
        groups = {}
        for order, row in enumerate(rows):
            if not row["bi"] or row["loi"] or not row["hoi"].strip():
                continue
            group = groups.setdefault(same_question(row["hoi"]),
                                      {"hoi": "", "lan": 0, "lan_cuoi": row["ts"], "chuyen_nguoi": 0})
            group["lan"] += 1
            group["chuyen_nguoi"] += row["chuyen_nguoi"]  # how many times the owner was told
            if row["ts"] >= group["lan_cuoi"]:
                group.update(hoi=row["hoi"], lan_cuoi=row["ts"], order=order)
        ranked = sorted(groups.values(), key=lambda g: (g["lan"], g["lan_cuoi"], g["order"]), reverse=True)
        return [{k: v for k, v in g.items() if k != "order"} for g in ranked[:GAP_LIMIT]]

    @staticmethod
    def _summary(rows):
        turns = [row for row in rows if not row["bo_qua"]]
        stuck = sum(row["bi"] for row in turns)
        return {"luot": len(turns), "bi": stuck, "chuyen_nguoi": sum(row["chuyen_nguoi"] for row in rows),
                "ty_le_bi": round(100 * stuck / len(turns), 1) if turns else 0.0,
                "lan_cuoi": rows[-1]["ts"] if rows else 0.0, "bo_qua": len(rows) - len(turns)}

    def _latest(self, bot_id):
        """The newest turn in which the AI ran. Reads only the end of the file."""
        path, size = self.path(bot_id), 1 << 16
        if path is None:
            return {}
        with self._lock:
            try:
                with open(path, "rb") as handle:
                    total = handle.seek(0, os.SEEK_END)
                    while True:
                        start = max(0, total - size)
                        handle.seek(start)
                        lines = handle.read().split(b"\n")[1 if start else 0:]
                        for line in reversed(lines):
                            raw = _parse(line) if line.strip() else None
                            if raw and (not raw.get("bo_qua") or raw.get("loi") or raw["bo_qua"] in _RAN):
                                return _shape(raw)
                        if not start:
                            return {}
                        size *= 8
            except OSError:
                return {}

    def last_error(self, bot_id):
        return self._latest(bot_id).get("loi", "")

    def last_warning(self, bot_id):
        """The last turn answered, but the engine ran with less than the owner set."""
        row = self._latest(bot_id)
        return "" if row.get("loi") else row.get("canh_bao", "")


def parse_limit(value, default=50):
    found = re.match(r"\s*(-?\d{1,9})\s*\Z", as_text(value))
    return max(1, min(500, int(found[1]))) if found else default
