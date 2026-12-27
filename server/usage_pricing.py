"""Price table: USD per million tokens, matched by the longest prefix of the model name."""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from usage_common import amount_or_none

log = logging.getLogger("naota.usage")

_FIELDS = ("in", "out", "cache_read", "cache_write")
FREE = dict.fromkeys(_FIELDS, 0.0)


class PriceTable:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._revision: tuple | None = ()
        self._prices: dict[str, dict] = {}
        self._memo: dict[str, dict | None] = {}

    def revision(self) -> tuple | None:
        """Changes whenever the file does; None while there is no file."""
        try:
            stat = self.path.stat()
        except OSError:
            return None
        return stat.st_mtime_ns, stat.st_size

    def version(self) -> str:
        """Names the table a stored estimate was made with."""
        revision = self.revision()
        return f"usage_pricing.json:{revision[0] // 10 ** 9 if revision else 0}"

    def _load(self) -> None:
        revision = self.revision()
        if revision == self._revision:
            return
        prices = {}
        if revision:
            try:
                table = json.loads(self.path.read_text(encoding="utf-8-sig"))["prices"]
                prices = {key.lower(): {name: amount_or_none(row.get(name)) or 0.0 for name in _FIELDS}
                          for key, row in table.items() if not key.startswith("_") and isinstance(row, dict)}
            except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
                log.warning("price table unreadable: %s", type(error).__name__)
        self._revision, self._prices, self._memo = revision, prices, {}

    def rates(self, model: str) -> dict | None:
        """Prices of a model, None when the table does not know it."""
        with self._lock:
            self._load()
            name = str(model or "").lower()
            if name not in self._memo:
                self._memo[name] = self._match(name)
            return self._memo[name]

    def _match(self, name: str) -> dict | None:
        if ":free" in name:
            return FREE
        spellings = (name, name.rsplit("/", 1)[-1])
        keys = [key for key in self._prices if key and any(text.startswith(key) for text in spellings)]
        return self._prices[max(keys, key=len)] if keys else None

    def cost(self, model: str, fresh: int, out: int, cache_read: int = 0, cache_write: int = 0) -> float | None:
        """USD of a turn, None when the price is unknown (which is not the same as free)."""
        rates = self.rates(model)
        if rates is None:
            return None
        return (fresh * rates["in"] + out * rates["out"] + cache_read * rates["cache_read"]
                + cache_write * rates["cache_write"]) / 1_000_000
