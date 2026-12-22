"""The owner's list of built-in capabilities they removed, kept in STATE_DIR so it survives updates.

Purpose
-------
Once the store opens, Naota is meant to ship a lean default core and let each owner add the
plugins, skills and connectors they want. Nothing has been pulled out yet; the mechanism exists
now so that removal does not arrive later as a hurried patch.

Where the choice is kept
------------------------
A removal is the owner's data, not part of the source tree. Docker mounts the code read-only
(``Dockerfile:81,112``) and a native install's ``git pull`` rewrites it (``update.sh``), so
STATE_DIR is the only place a choice outlives an update. Bundled plugins already work this way:
``plugins_host`` stores their on/off state in ``STATE_DIR/plugins.json`` and never edits the
app's ``plugin.yaml``.

Hidden, not deleted
-------------------
A removed built-in disappears from the main list, from every engine and from every prompt, but
its file stays in the image. Deleting the real file gives ``EACCES`` under Docker, and on a
native install the next ``git pull`` brings it back; something that returns on its own is worse
than something switched off. The flip side is that reinstalling is one click, which is what makes
removal safe to offer.

Connections made from a removed core connector are left alone: they are the owner's, and the
connector was only their template. Such an orphaned connection must be refused by ``mcp_store``
rather than quietly dialled with default permissions.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading

from config import STATE_DIR

STORE = STATE_DIR / 'core-off.json'

# Kinds of bundled capability that can be removed. Each one is also a top-level key of the file.
LOAI = ('connectors',)

_state_lock = threading.RLock()
# The parsed file, remembered against (mtime_ns, size) of the file. The size is part of the key
# because some file systems keep whole seconds only, and "remove, then reinstall a moment later"
# is exactly what owners do most (plugins_host.invalidate reasons the same way).
_cache: dict = {'sig': None, 'data': {}}


def _file_signature():
    """(mtime_ns, size) of the store file, or None when it cannot be stat'ed."""
    with contextlib.suppress(OSError):
        info = STORE.stat()
        return info.st_mtime_ns, info.st_size


def _clean_ids(raw) -> list:
    unique = {str(item) for item in raw or []}
    return sorted(item for item in unique if item.strip())


def _load_file() -> dict:
    """Removed ids per kind, de-duplicated and sorted. Raises if the file is not a JSON object."""
    parsed = json.loads(STORE.read_text(encoding='utf-8'))
    if not isinstance(parsed, dict):
        raise ValueError('gốc phải là object')
    return {kind: _clean_ids(parsed.get(kind)) for kind in LOAI}


def _doc() -> dict:
    with _state_lock:
        sig = _file_signature()
        if sig is not None and sig == _cache['sig']:
            return _cache['data']
        data: dict = {}
        if sig is not None:
            try:
                data = _load_file()
            except Exception as exc:
                # When the file cannot be read, treat it as "nothing removed", never as "all
                # removed": in doubt the owner should see every capability, not an empty Naota.
                print(f'[core_off] lỗi đọc {STORE.name}: {exc}', file=sys.stderr)
        _cache['sig'], _cache['data'] = sig, data
        return data


def signature():
    """A value other caches mix into their own key.

    ``mcp_catalog.load()`` caches by the mtime of its catalog file, which never changes, so
    without this a removed connector would never drop out of the catalog."""
    with _state_lock:
        return _file_signature()


def da_go(loai: str) -> set:
    """Ids removed for the kind ``loai``."""
    removed = _doc().get(loai)
    return set(removed) if removed else set()


def la_da_go(loai: str, cid: str) -> bool:
    removed = da_go(loai)
    return str(cid) in removed


def _write_file(contents: dict) -> None:
    """Save through a temp file and an atomic replace (the way plugins_host._write_state does).

    This file decides what the owner gets to see, so a write cut short must never leave broken
    JSON behind."""
    text = json.dumps(contents, ensure_ascii=False, indent=1)
    tmp = STORE.with_suffix('.json.tmp')
    try:
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding='utf-8')
        tmp.replace(STORE)
    except OSError as exc:
        print(f'[core_off] ghi {STORE.name}: {exc}', file=sys.stderr)
        raise


def dat(loai: str, cid: str, off: bool) -> bool:
    """Remove (``off`` True) or reinstall (``off`` False) one bundled capability. Returns ``off``."""
    if loai not in LOAI:
        raise ValueError(f'loại không hợp lệ: {loai}')
    target = str(cid or '').strip()
    if not target:
        raise ValueError('thiếu id')
    with _state_lock:
        current = _doc()
        contents = {kind: list(current.get(kind) or []) for kind in LOAI}
        for kind, ids in current.items():
            contents.setdefault(kind, list(ids))
        others = set(contents[loai]) - {target}
        contents[loai] = sorted(others | {target} if off else others)
        _write_file(contents)
        # Forget the cached copy; the next read goes back to disk.
        _cache['sig'], _cache['data'] = None, {}
        # mcp_catalog trusts its last check for CHECK_S seconds, so nudge it.
        with contextlib.suppress(Exception):
            import mcp_catalog

            mcp_catalog.invalidate()
        return off
