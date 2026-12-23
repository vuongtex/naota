"""How much shaping saved: a small log of sizes, never of content."""
import datetime
import json
import os
import threading

FILE_NAME = "tool_result_sizes.jsonl"
FILE_MAX = 5_000_000    # imposed: each of the two files
OVER_CAP = 8000         # imposed
SOURCES_SHOWN = 10      # imposed

# Shapes written by this group, then those other units write. True: replaced by a kept copy.
SHAPES = {"whole": False, "minified": False, "table": True, "part": True, "outline": True, "text": True,
          "raw": False, "query": False, "repeat": False, "sections": False}


class SizeLog:
    """`old_shape(shape)` tells what a word of an earlier version means:
    (the AI read it, it was replaced by a kept copy). Unknown words are not counted."""

    def __init__(self, data_dir, old_shape=lambda shape: (False, False), now=datetime.datetime.now):
        self.path = os.path.join(os.fspath(data_dir), FILE_NAME)
        self._old_shape, self._now = old_shape, now
        self._lock = threading.Lock()
        self._small = [0, 0]

    def small(self, chars):
        """A result too short to deserve a line; it travels with the next line."""
        with self._lock:
            self._small[0] += 1
            self._small[1] += chars

    def add(self, tool, raw_chars, sent_chars, shape, conn_id="", label=""):
        line = {"ts": self._now().replace(microsecond=0, tzinfo=None).isoformat(), "conn_id": str(conn_id or ""),
                "label": str(label or ""), "tool": str(tool or ""), "raw_chars": int(raw_chars),
                "sent_chars": int(sent_chars), "shape": shape}
        with self._lock:
            small = self._small
            if small[0]:
                line["small_calls"], line["small_chars"] = small
            written = json.dumps(line, ensure_ascii=False).encode("utf-8", "replace") + b"\n"
            try:
                if os.path.exists(self.path) and os.path.getsize(self.path) + len(written) > FILE_MAX:
                    os.replace(self.path, self.path + ".1")
                with open(self.path, "ab") as out:
                    out.write(written)
                self._small = [0, 0]
            except (OSError, ValueError):
                pass  # measuring never gets in the way of the call

    def summary(self, days=7, shaping_on=True, chars_per_token=3):
        """The payload of GET /connect/result-stats. Reads two files: keep it off the event loop."""
        days = min(90, max(1, days if isinstance(days, int) else 7))
        since = (self._now() - datetime.timedelta(days=days)).replace(microsecond=0, tzinfo=None).isoformat()
        with self._lock:
            calls, small = self._small
        raw = sent = small
        stored = over = 0
        oldest, sources = "", {}
        for line in self._lines():
            try:
                stamp, shape = line["ts"], line["shape"]
                was, now = int(line["raw_chars"]), int(line["sent_chars"])
                few, few_chars = int(line.get("small_calls") or 0), int(line.get("small_chars") or 0)
                counts, kept = (True, SHAPES[shape]) if shape in SHAPES else self._old_shape(shape)
                if not counts or datetime.datetime.fromisoformat(stamp).isoformat() < since:
                    continue
            except Exception:  # torn or foreign line
                continue
            oldest = min(oldest or stamp, stamp)
            calls += 1 + few
            raw += was + few_chars
            sent += now + few_chars
            stored += bool(kept)
            over += was > OVER_CAP
            name = str(line.get("label") or line.get("conn_id") or "")
            row = sources.setdefault((name, str(line.get("tool") or "")), [0, 0, 0])
            row[0] += 1
            row[1] += was
            row[2] += now
        saved = max(0, raw - sent)
        # With shaping off nothing is saved, and the heaviest source is still worth naming.
        ranked = sorted(sources.items(), key=lambda item: (item[1][2] - item[1][1], -item[1][1], item[0]))
        return {"days": days, "since": oldest, "calls": calls, "raw_chars": raw, "sent_chars": sent,
                "stored": stored, "over_cap": over, "saved_chars": saved,
                "saved_pct": round(100 * saved / raw, 1) if raw else 0,
                "saved_tokens_est": int(saved / (chars_per_token or 3)), "shaping_on": bool(shaping_on),
                "by_tool": [{"source": name, "tool": tool, "calls": row[0], "raw_chars": row[1], "sent_chars": row[2]}
                            for (name, tool), row in ranked[:SOURCES_SHOWN]]}

    def _lines(self):
        for path in (self.path + ".1", self.path):
            try:
                with open(path, encoding="utf-8", errors="replace") as lines:
                    for line in lines:
                        try:
                            row = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(row, dict):
                            yield row
            except OSError:
                continue
