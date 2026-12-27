"""The ledger of one brain: which sentences led to which skill. File: Naota/skill-routing.json."""
import json
import os
import tempfile
import threading
import time
from collections import OrderedDict

from skill_match import content, fold, words

SENTENCES_MAX = 20      # at least 12 is imposed
SENTENCE_CHARS = 400    # at least 240 is imposed
FLUSH_COUNT = 25
FLUSH_SECONDS = 300
BRAINS_MAX = 64


def sentence_key(text):
    """The same for two spellings that differ in accents, case or punctuation only."""
    return " ".join(words(text, True))


def _count(value):
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else 0


class Ledger:
    """Counts wait in memory; a sentence learned or dropped is written at once."""

    def __init__(self, brain, clock=time.time):
        self.path = os.path.join(brain, "Naota", "skill-routing.json")
        self._brain, self._clock = brain, clock
        self._lock = threading.RLock()
        self._mark, self._extra, self._skills, self._broken = "never", {}, {}, False
        self._waiting, self._flushed = {}, clock()

    # --- Reading ---

    def _stat(self):
        try:
            info = os.stat(self.path)
            return info.st_mtime_ns, info.st_size
        except OSError:
            return None

    def _read(self):
        mark = self._stat()
        if mark == self._mark:
            return
        self._mark, self._extra, self._skills, self._broken = mark, {}, {}, False
        if mark is None:
            return
        try:
            with open(self.path, encoding="utf-8-sig") as file:
                data = json.load(file)
            skills = data["skills"]
            for slug, row in skills.items():
                if isinstance(row, dict):
                    self._skills[slug] = {"shown": _count(row.get("shown")), "used": _count(row.get("used")),
                                          "learned": self._sentences(row.get("learned"))}
            self._extra = {key: value for key, value in data.items() if key not in ("version", "skills")}
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            self._broken, self._skills = True, {}

    @staticmethod
    def _sentences(rows):
        out = []
        for row in rows if isinstance(rows, list) else ():
            if isinstance(row, dict) and isinstance(row.get("text"), str) and row["text"].strip():
                at = row.get("at")
                out.append({"text": row["text"], "n": _count(row.get("n")) or 1,
                            "at": at if isinstance(at, (int, float)) and not isinstance(at, bool) else 0})
        return out

    def view(self):
        """{slug: (shown, used, [(exact words, folded words, times)])}, counts not yet written included."""
        with self._lock:
            self._read()
            out = {}
            for slug in {*self._skills, *self._waiting}:
                row, wait = self._skills.get(slug, {}), self._waiting.get(slug, (0, 0))
                learned = row.get("learned", ())
                for sentence in learned:
                    if "_words" not in sentence:
                        sentence["_words"] = content(sentence["text"], False), content(sentence["text"], True)
                out[slug] = (row.get("shown", 0) + wait[0], row.get("used", 0) + wait[1],
                             [(*sentence["_words"], sentence["n"]) for sentence in learned])
            return out

    def sentences(self, slug):
        with self._lock:
            self._read()
            rows = self._skills.get(slug, {}).get("learned", ())
            return [{key: row[key] for key in ("text", "n", "at")} for row in rows]

    # --- Writing ---

    def count(self, slugs, shown=0, used=0):
        with self._lock:
            for slug in slugs:
                before = self._waiting.get(slug, (0, 0))
                self._waiting[slug] = before[0] + shown, before[1] + used
            waiting = sum(map(sum, self._waiting.values()))
            if waiting >= FLUSH_COUNT or self._clock() - self._flushed >= FLUSH_SECONDS:
                self.flush()

    def flush(self):
        with self._lock:
            self._read()
            self._flushed = self._clock()
            if self._waiting and not self._broken:  # counts alone are no reason to overwrite a damaged file
                self._write()

    def learn(self, slug, text):
        text = " ".join(text.split())[:SENTENCE_CHARS]
        with self._lock:
            self._read()
            rows = self._skills.setdefault(slug, {"shown": 0, "used": 0, "learned": []})["learned"]
            key = sentence_key(text)
            row = next((row for row in rows if sentence_key(row["text"]) == key), None)
            if row:
                row["n"] += 1
                row["at"] = self._clock()
            else:
                if len(rows) >= SENTENCES_MAX:
                    rows.remove(min(rows, key=lambda old: (old["n"], old["at"])))
                rows.append({"text": text, "n": 1, "at": self._clock()})
            self._write()

    def forget(self, slug, text=None):
        """Drop one sentence, or all of them. How many went."""
        with self._lock:
            self._read()
            row = self._skills.get(slug)
            if not row:
                return 0
            key = None if text is None else sentence_key(text)
            kept = [] if text is None else [one for one in row["learned"] if sentence_key(one["text"]) != key]
            gone = len(row["learned"]) - len(kept)
            if gone:
                row["learned"] = kept
                self._write()
            return gone

    def _write(self):
        for slug, (shown, used) in self._waiting.items():
            row = self._skills.setdefault(slug, {"shown": 0, "used": 0, "learned": []})
            row["shown"] += shown
            row["used"] += used
        self._waiting = {}
        skills = {slug: {**row, "learned": [{key: one[key] for key in ("text", "n", "at")} for one in row["learned"]]}
                  for slug, row in sorted(self._skills.items())}
        text = json.dumps({"version": 1, **self._extra, "skills": skills}, ensure_ascii=False, indent=1)
        temporary = ""
        try:
            if not os.path.isdir(self._brain):
                return
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            handle, temporary = tempfile.mkstemp(dir=os.path.dirname(self.path), prefix=".skill-routing-")
            with os.fdopen(handle, "w", encoding="utf-8", errors="replace", newline="\n") as file:
                file.write(text)
            for attempt in range(5):
                try:
                    os.replace(temporary, self.path)
                    break
                except PermissionError:  # Windows: a backup or an editor holds the file for a moment
                    if attempt == 4:
                        raise
                    time.sleep(0.02)
            self._mark, self._broken = self._stat(), False
        except OSError:  # cannot write: what was learned still works until the restart
            if temporary and os.path.exists(temporary):
                os.remove(temporary)


class Ledgers:
    """One ledger per brain, the least used let go first."""

    def __init__(self, clock=time.time):
        self._items, self._lock, self._clock = OrderedDict(), threading.Lock(), clock

    def of(self, brain):
        old = None
        with self._lock:
            ledger = self._items.get(brain)
            if ledger is None:
                ledger = self._items[brain] = Ledger(brain, self._clock)
                if len(self._items) > BRAINS_MAX:
                    _, old = self._items.popitem(last=False)
            self._items.move_to_end(brain)
        if old:
            old.flush()
        return ledger

    def flush(self):
        with self._lock:
            ledgers = list(self._items.values())
        for ledger in ledgers:
            ledger.flush()


def teaches(text):
    """Is there enough in this sentence to recognise it again?"""
    return len(content(text, True)) >= 2 and fold(text).strip() != ""
