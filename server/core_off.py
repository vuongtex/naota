"""Removal of capabilities bundled with Naota, recorded in STATE_DIR so the owner's choice sticks.

Why a module of its own
-----------------------
When the store goes live, Naota should ship a small default core and let the owner add the plugins,
skills and connectors they want. Nothing has been taken out yet, but the mechanism has to be in
place before then, or removal would land later as a rushed patch.

A single principle drives it: **a removal is part of the owner's data, not of the source tree.**
Under Docker the code is read-only (``Dockerfile:81,112``), and on a native install ``git pull``
overwrites it (``update.sh``), which leaves STATE_DIR as the one place a choice survives an update.
Bundled plugins work the same way already: ``plugins_host`` records whether they are on in
``STATE_DIR/plugins.json`` and leaves the app's ``plugin.yaml`` alone.

Removing hides; it never deletes
--------------------------------
A removed built-in leaves the main list, every engine and every prompt, while its file stays in
the image. Deleting the actual file fails with ``EACCES`` under Docker, and on a native install the
next ``git pull`` restores it; a thing that comes back by itself is worse than a thing turned off.
In return it takes one click to bring back, and that is what makes removing safe.

Removing a core connector does not touch the connections built from it: those belong to the owner
and the connector is only their template. A connection left without its template is an orphan, and
``mcp_store`` must refuse to dial it rather than quietly run it with default permissions.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading

from config import STATE_DIR

STORE = STATE_DIR / 'core-off.json'

# The kinds of bundled capability that may be removed; each name is also its key in the JSON file.
LOAI = ('connectors',)

_guard = threading.RLock()
# Keyed on (mtime_ns, size), not the mtime by itself: a few file systems store whole seconds only,
# and removing then reinstalling within the same second is the most common thing owners do. The
# same reasoning as plugins_host.invalidate.
_cache: dict = {'sig': None, 'data': {}}


def _stamp():
    with contextlib.suppress(OSError):
        info = STORE.stat()
        return info.st_mtime_ns, info.st_size


def _remember(stamp, removals: dict) -> dict:
    _cache.update(sig=stamp, data=removals)
    return removals


def _normalise(values) -> list:
    kept = {str(v) for v in values or []}
    return sorted(v for v in kept if v.strip())


def _parse_store() -> dict:
    """Every kind's removed ids, unique and sorted; raises when the file is not a JSON object."""
    loaded = json.loads(STORE.read_text(encoding='utf-8'))
    if not isinstance(loaded, dict):
        raise ValueError('gốc phải là object')
    return {name: _normalise(loaded.get(name)) for name in LOAI}


def _doc() -> dict:
    with _guard:
        stamp = _stamp()
        if stamp is not None and stamp == _cache['sig']:
            return _cache['data']
        removals = {}
        if stamp is not None:
            try:
                removals = _parse_store()
            except Exception as exc:
                # An unreadable file means nothing was removed, never that everything was: in
                # doubt the owner should see every capability rather than an empty Naota.
                print(f'[core_off] lỗi đọc {STORE.name}: {exc}', file=sys.stderr)
        return _remember(stamp, removals)


def signature():
    """A value other caches fold into their own key.

    ``mcp_catalog.load()`` caches on the mtime of its catalog file, which nobody edits, so without
    this value a removed connector would never disappear from it."""
    with _guard:
        return _stamp()


def da_go(loai: str) -> set:
    """The ids removed for one kind of capability."""
    ids = _doc().get(loai) or ()
    return set(ids)


def la_da_go(loai: str, cid: str) -> bool:
    removed = da_go(loai)
    return str(cid) in removed


def _stage(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def _save(contents: dict) -> None:
    """Write through a temp file and a replace, like plugins_host._write_state.

    This file decides what the owner sees, so an interrupted write must not leave broken JSON."""
    payload = json.dumps(contents, ensure_ascii=False, indent=1)
    tmp = STORE.with_suffix('.json.tmp')
    try:
        _stage(tmp, payload)
        tmp.replace(STORE)
    except OSError as exc:
        print(f'[core_off] ghi {STORE.name}: {exc}', file=sys.stderr)
        raise


def dat(loai: str, cid: str, off: bool) -> bool:
    """Remove (``off`` True) or bring back (``off`` False) one bundled capability; returns ``off``."""
    if loai not in LOAI:
        raise ValueError(f'loại không hợp lệ: {loai}')
    wanted = str(cid or '').strip()
    if not wanted:
        raise ValueError('thiếu id')
    with _guard:
        updated = {name: list(values) for name, values in _doc().items()}
        for name in LOAI:
            updated.setdefault(name, [])
        ids = set(updated[loai])
        (ids.add if off else ids.discard)(wanted)
        updated[loai] = sorted(ids)
        _save(updated)
        # Drop the cached copy so the next read goes back to the file.
        _remember(None, {})
        with contextlib.suppress(Exception):
            import mcp_catalog

            # The catalog trusts its previous check for a short while (mcp_catalog.CHECK_S).
            mcp_catalog.invalidate()
        return off
