"""Times that survive a restart: when staff last answered by hand in each chat.

A bot steps aside for a few minutes after a person answered. Those moments lived in memory only, so
a restart (an update, a reboot) made the bot talk over the person at once. `KeptTimes` is the same
dict, saved in the inbox database (`conversations.sync_state`). What is older than the longest
step-aside an owner can set is not saved."""

from __future__ import annotations

import json
import sys
import time

MAX_AGE_S = 4 * 3600  # chatbot_store._YIELD_MINUTES_MAX


class KeptTimes(dict):
    """{key tuple of strings: unix time}. Read from disk on first use; every change is saved."""

    def __init__(self, name: str):
        super().__init__()
        self._name, self._loaded = f'kept_times:{name}', False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            import conversations

            for *key, at in json.loads(conversations.doc_trang_thai(self._name) or '[]'):
                super().setdefault(tuple(key), float(at))
        except Exception as exc:  # noqa: BLE001 - unreadable: start empty, as before
            print(f'[{self._name}] not read: {type(exc).__name__}: {exc}', file=sys.stderr)

    def _save(self) -> None:
        import conversations

        oldest = time.time() - MAX_AGE_S
        rows = [[*key, at] for key, at in self.items() if at > oldest]
        conversations.ghi_trang_thai(self._name, json.dumps(rows))  # never raises

    def get(self, key, default=None):
        self._load()
        return super().get(key, default)

    def __setitem__(self, key, at) -> None:
        self._load()
        super().__setitem__(key, at)
        self._save()

    def pop(self, key, default=None):
        self._load()
        if key not in self:
            return default
        found = super().pop(key)
        self._save()
        return found
