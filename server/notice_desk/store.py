"""One JSON state file, held in memory and rewritten whole when it changes."""
from __future__ import annotations

import itertools
import json
import logging
import math
import os
import threading
from pathlib import Path
from typing import Callable

log = logging.getLogger("notice_desk")


def is_number(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def number(value) -> float:
    return value if is_number(value) else 0


def section(raw: dict, name: str, kind: type):
    """A part of the file, or an empty one when it has the wrong type."""
    value = raw.get(name)
    return value if isinstance(value, kind) else kind()


def keep_newest(table: dict, limit: int) -> None:
    """Dicts here are kept in write order, so the first keys are the oldest."""
    for key in list(table)[:max(0, len(table) - limit)]:
        del table[key]


class JsonFile:
    """Callers hold `lock` around data() and save(), so no update is lost.

    clean: (raw) -> only the usable parts.
    carry: (data, extra) -> adds to `data` what was counted while the file was locked.
    """

    def __init__(self, path: Path, clean: Callable[[dict], dict],
                 carry: Callable[[dict, dict], None]):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.broken = False  # running on defaults; cleared by the owner's next order
        self._clean, self._carry = clean, carry
        self._data: dict | None = None
        self._stand_in: dict | None = None  # used while the file exists but cannot be opened
        self._rescue = False  # the file holds something we could not use
        self._unsaved = False

    def data(self, strict: bool = False) -> dict:
        """`strict` raises OSError while the file exists but cannot be opened, so an owner's
        order is refused instead of being applied to blanks and lost."""
        if self._data is None:
            try:
                self._load()
            except OSError as error:
                log.warning("cannot open %s: %s", self.path, error)
                self.broken = True
                if strict:
                    raise
                self._stand_in = self._stand_in or self._clean({})
                return self._stand_in  # the next call tries the file again
        if self._unsaved:  # an earlier write failed
            self.save()
        if strict:
            self.broken = False
        return self._data

    def _load(self) -> None:
        raw: object = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError) as error:
            log.warning("%s is damaged, starting blank: %s", self.path, error)
            raw = None
        self.broken = not isinstance(raw, dict)
        known = raw if isinstance(raw, dict) else {}
        cleaned = self._clean(known)
        self._rescue = self.broken or any(known[name] != part for name, part in cleaned.items()
                                          if name in known)
        self._data = {**known, **cleaned}
        if self._stand_in:
            self._carry(self._data, self._stand_in)
            self._stand_in, self._unsaved = None, True

    def save(self) -> bool:
        if self._data is None:
            log.warning("not writing %s: its content was never read", self.path)
            return False
        temp = self.path.with_name(self.path.name + ".tmp")
        self._unsaved = True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self._rescue and self.path.exists():
                self._set_aside()
            self._rescue = False
            with open(temp, "w", encoding="utf-8") as out:
                out.write(json.dumps(self._data))
                out.flush()
                os.fsync(out.fileno())
            os.replace(temp, self.path)
            self._unsaved = False
        except (OSError, TypeError, ValueError) as error:
            log.warning("cannot write %s, keeping it in memory: %s", self.path, error)
        return not self._unsaved

    def _set_aside(self) -> None:
        """Copies the damaged file next to itself, never over an earlier copy."""
        content = self.path.read_bytes()
        for turn in itertools.count(1):
            copy = self.path.with_name(self.path.name + ".bad" + (f"-{turn}" if turn > 1 else ""))
            try:
                with open(copy, "xb") as out:
                    out.write(content)
                return
            except FileExistsError:
                if copy.read_bytes() == content:
                    return
