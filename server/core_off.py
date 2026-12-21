"""Let the owner remove capabilities that ship with Naota; the removals are kept in STATE_DIR.

Why this needs its own module
-----------------------------
Once the store is live, Naota is meant to arrive with a small default core and let the owner pick
the plugins, skills and connectors they want on top. Nothing has been removed so far, but the
machinery must exist before that day, otherwise removal arrives as a hurried patch.

The one rule behind it: **a removal belongs to the owner's data, not to the source tree.** Inside
Docker the code is read-only (``Dockerfile:81,112``); on a native install ``git pull`` rewrites it
(``update.sh``). STATE_DIR is therefore the only place where a choice outlives an update. Bundled
plugins already follow this: ``plugins_host`` keeps their on/off state in ``STATE_DIR/plugins.json``
and never touches the app's ``plugin.yaml``.

Removing hides, it does not delete
----------------------------------
A removed built-in drops out of the main list, out of every engine and out of every prompt, but its
file stays in the image. Deleting the real file fails with ``EACCES`` under Docker, and a native
install gets it back on the next ``git pull``; something that reappears on its own is worse than
something that is switched off. The upside is that one click brings it back, which is exactly why
removing is safe.

Removing a core connector leaves the connections made from it alone: those are the owner's data,
the connector is only their template. A connection without a template is an orphan, and
``mcp_store`` has to refuse to dial it instead of running it silently with default permissions.
"""

from __future__ import annotations

import contextlib
import json
import sys
import threading

from config import STATE_DIR

STORE = STATE_DIR / 'core-off.json'

# Kinds of default capability that can be removed. Each name doubles as its key in the JSON file.
LOAI = ('connectors',)

_guard = threading.RLock()
# The cache key is (mtime_ns, size) rather than the mtime alone. Some file systems only keep whole
# seconds, and remove-then-reinstall inside one second is what owners do most often. Same idea as
# plugins_host.invalidate.
_cache: dict = {'sig': None, 'data': {}}


def _stamp():
    try:
        meta = STORE.stat()
    except OSError:
        return None
    return meta.st_mtime_ns, meta.st_size


def _keep(stamp, removals: dict) -> dict:
    _cache['sig'] = stamp
    _cache['data'] = removals
    return removals


def _clean_ids(raw) -> list:
    unique = set()
    for item in raw or []:
        text = str(item)
        if text.strip():
            unique.add(text)
    return sorted(unique)


def _load_file() -> dict:
    """The removed ids of every kind, sorted and unique; raises if the file is not a JSON object."""
    document = json.loads(STORE.read_text(encoding='utf-8'))
    if not isinstance(document, dict):
        raise ValueError('gốc phải là object')
    return {kind: _clean_ids(document.get(kind)) for kind in LOAI}


def _doc() -> dict:
    with _guard:
        stamp = _stamp()
        if stamp is None:
            return _keep(None, {})
        if stamp == _cache['sig']:
            return _cache['data']
        try:
            removals = _load_file()
        except Exception as exc:
            # A broken file means nothing is removed, never that everything is: when unsure, the
            # owner is better off seeing every capability than an empty Naota.
            print(f'[core_off] lỗi đọc {STORE.name}: {exc}', file=sys.stderr)
            removals = {}
        return _keep(stamp, removals)


def signature():
    """A token for other caches to mix into their own key.

    ``mcp_catalog.load()`` caches on its catalog file's mtime. Without this token a removed
    connector would only disappear after the catalog file changed, and nobody edits that file.
    """
    with _guard:
        return _stamp()


def da_go(loai: str) -> set:
    """Ids removed for one kind of capability."""
    return set(_doc().get(loai) or ())


def la_da_go(loai: str, cid: str) -> bool:
    removed = da_go(loai)
    return str(cid) in removed


def _save(contents: dict) -> None:
    """Write via a temp file plus replace (as plugins_host._write_state does).

    This file decides what the owner sees, so a write cut short must never leave half a JSON.
    """
    tmp = STORE.with_suffix('.json.tmp')
    text = json.dumps(contents, ensure_ascii=False, indent=1)
    try:
        STORE.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(text, encoding='utf-8')
        tmp.replace(STORE)
    except OSError as exc:
        print(f'[core_off] ghi {STORE.name}: {exc}', file=sys.stderr)
        raise


def dat(loai: str, cid: str, off: bool) -> bool:
    """Remove (``off`` True) or restore (``off`` False) one default capability; returns ``off``."""
    if loai not in LOAI:
        raise ValueError(f'loại không hợp lệ: {loai}')
    target = str(cid or '').strip()
    if not target:
        raise ValueError('thiếu id')
    with _guard:
        contents = {kind: list(ids) for kind, ids in _doc().items()}
        for kind in LOAI:
            contents.setdefault(kind, [])
        chosen = set(contents[loai])
        (chosen.add if off else chosen.discard)(target)
        contents[loai] = sorted(chosen)
        _save(contents)
        # Forget the cached copy so the next read goes to the file again.
        _keep(None, {})
        with contextlib.suppress(Exception):
            import mcp_catalog

            # The catalog trusts its last check for a short time (mcp_catalog.CHECK_S).
            mcp_catalog.invalidate()
        return off
