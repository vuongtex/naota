"""The words of the interface (`dashboard/i18n/<code>.json`) for server code.

A message that sends the owner to a page or a button has to use the names on their screen, and
those get renamed. Reading them by key keeps the two together."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import lang_registry
import localefmt

_FOLDER = Path(__file__).resolve().parent.parent / 'dashboard' / 'i18n'
_lock = threading.Lock()
_loaded: dict[str, tuple[int, dict]] = {}  # language -> (file time, its words)


def _dictionary(code: str) -> dict:
    """The words of one language; {} when this install has no such file."""
    path = _FOLDER / f'{code}.json'
    try:
        stamp = path.stat().st_mtime_ns
        with _lock:
            known = _loaded.get(code)
        if known and known[0] == stamp:
            return known[1]
        words = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    with _lock:
        _loaded[code] = (stamp, words)
    return words


def words(key: str) -> str:
    """The sentence behind a key in the reader's language, placeholders untouched. The key itself
    when no language file has it."""
    reader = localefmt.ngon_ngu_giao_dien()
    codes = dict.fromkeys((reader, lang_registry.DU_PHONG_GIAO_DIEN, lang_registry.MAC_DINH))
    return next((text for text in (_dictionary(code).get(key) for code in codes) if text), key)
