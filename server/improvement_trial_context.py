"""Read-only snapshots, exact to the byte, of the sources a host context plan names.

Schema of the surface, the roots that are allowed and whether the plan is complete are all the
host's call. This module just reads what it is given: it does not assemble a production prompt,
fix memory, read settings, or decide by itself that a live surface is fully covered.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import stat

from evidence_store import redact
from improvement_blobs import (
    MAX_ASSET_BYTES,
    AssetUnavailable,
    check_ancestry,
)
from improvement_cases import _frozen, output_path
from improvement_store import _hash, _json

# Public caps: how many sources one capture may list, and how big its plan metadata may be.
MAX_CONTEXT_SOURCES = 100
MAX_PLAN_METADATA_BYTES = 16384

_REF_BYTE_LIMIT = 400
_REPARSE_FLAG = 0x400
_OPEN_MODE = os.O_RDONLY
for _extra in ('O_NOFOLLOW', 'O_BINARY', 'O_NONBLOCK'):
    _OPEN_MODE |= getattr(os, _extra, 0)
del _extra
_MISSING_TEXT = '[optional source absent]'
_EXCLUSION_KINDS = (list, tuple, set, frozenset)
_READ_ERRORS = (AssetUnavailable, OSError, UnicodeError, RuntimeError)


@dataclass(frozen=True)
class ContextSource:
    """A protected source descriptor that only the host creates, never one built from client JSON."""

    ref: str
    root: Path
    relative: str
    required: bool = True


def _short(reason: str) -> ValueError:
    return ValueError('insufficient_source: ' + reason)


@contextlib.contextmanager
def _unavailable(reason, kinds):
    """Turn any of `kinds` raised inside the block into an insufficient-source error."""
    try:
        yield
    except kinds as error:
        raise _short(reason) from error


def _require_regular(info):
    if not stat.S_ISREG(info.st_mode):
        raise _short('context_source_not_file')


def _printable(text):
    return all(ord(ch) >= 32 and ord(ch) != 127 for ch in text)


def _ref(value):
    """Give back `value` when it is a tidy reference string; otherwise `invalid_context_ref`."""
    if (
        not isinstance(value, str)
        or not value
        or value != value.strip()
        or len(value.encode('utf-8')) > _REF_BYTE_LIMIT
        or not _printable(value)
    ):
        raise ValueError('invalid_context_ref')
    return value


def _root(value):
    """The resolved form of an absolute directory root with no links in it, or an error."""
    if not isinstance(value, Path) or not value.is_absolute() or '..' in value.parts:
        raise ValueError('invalid_context_root')
    with _unavailable('context_root_unavailable', (AssetUnavailable, OSError, RuntimeError)):
        _check_path(value)
        real = value.resolve(strict=True)
        is_folder = real.is_dir()
    if is_folder:
        return real
    raise _short('context_root_unavailable')


def _same_file_marks(info):
    """The fields every look at one file has to agree on."""
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _is_link(info):
    flags = getattr(info, 'st_file_attributes', 0)
    return stat.S_ISLNK(info.st_mode) or bool(flags & _REPARSE_FLAG)


def _check_path(path):
    """Reject a symlink or a Windows junction at any point of `path`.

    `exists()` follows links and says False for a broken junction, so every lexical part is
    lstat-ed on its own before a missing optional file is allowed.
    """
    check_ancestry(path)
    chain = [*reversed(path.parents), path]
    for piece in chain:
        try:
            info = piece.lstat()
        except FileNotFoundError:
            info = None
        if info is not None and _is_link(info):
            raise AssetUnavailable('linked_context_path')


def _held_steady(raw, before, opened, finished, after):
    # On Windows the path stat and the descriptor stat do not agree on ctime, so ctime is only
    # compared inside one API; device, inode, size and mtime must match across all four looks.
    if len(raw) > MAX_ASSET_BYTES:
        return False
    marks = [_same_file_marks(item) for item in (before, opened, finished, after)]
    if any(marks[0] != other for other in marks[1:]):
        return False
    return before.st_ctime_ns == after.st_ctime_ns and opened.st_ctime_ns == finished.st_ctime_ns


def _read_checked(target, pre_open):
    """Bytes of the regular file `target` (stat-ed beforehand as `pre_open`), with proof it
    stayed the same during the read."""
    _require_regular(pre_open)
    if pre_open.st_size > MAX_ASSET_BYTES:
        raise _short('context_source_too_large')
    descriptor = os.open(target, _OPEN_MODE)
    with os.fdopen(descriptor, 'rb') as stream:
        opened = os.fstat(stream.fileno())
        _require_regular(opened)
        data = stream.read(MAX_ASSET_BYTES + 1)
        finished = os.fstat(stream.fileno())
    _check_path(target)
    if not _held_steady(data, pre_open, opened, finished, target.stat()):
        raise _short('context_source_changed')
    return data


def _describe(source, root):
    return dict(ref=source.ref, root=str(root), relative=source.relative, required=source.required)


def _read(source):
    """One source's snapshot: (metadata record, its text, or None for an absent optional file)."""
    folder = _root(source.root)
    if source.root != folder:
        raise _short('context_root_changed')
    location = folder / source.relative
    base = _describe(source, folder)
    seen = False  # flips once the file was observed, so vanishing afterwards counts as a change
    try:
        _check_path(location)
        first = location.stat()
        seen = True
        data = _read_checked(location, first)
        text = data.decode('utf-8', errors='strict')
        if text != redact(text):
            raise _short('credential_bearing_context')
    except FileNotFoundError as error:
        if seen:
            raise _short('context_source_changed') from error
        if not source.required:
            return dict(base, present=False, identity=None, hash=None), None
        raise _short('required_context_source_missing') from error
    except _READ_ERRORS as error:
        raise _short('context_source_unavailable') from error
    marks = {'dev': first.st_dev, 'ino': first.st_ino, 'ctime_ns': first.st_ctime_ns}
    found = dict(base, present=True, identity=_hash(marks), hash=hashlib.sha256(data).hexdigest())
    return found, text


def _validated_plan(sources, excluded):
    """Vet each source descriptor and return the normalised ContextSource list."""
    banned = {name.casefold() for name in excluded}
    accepted, refs_seen, places_seen = [], set(), set()
    for item in sources:
        if type(item) is not ContextSource or type(item.required) is not bool:
            raise ValueError('invalid_context_source')
        ref = _ref(item.ref)
        relative = output_path(item.relative)
        root = _root(item.root)
        folded_ref = ref.casefold()
        if folded_ref in banned or relative.casefold() in banned:
            raise ValueError('excluded_context_source')
        place = str(root / relative).casefold()
        if folded_ref in refs_seen or place in places_seen:
            raise ValueError('duplicate_context_source')
        refs_seen.add(folded_ref)
        places_seen.add(place)
        accepted.append(ContextSource(ref, root, relative, item.required))
    return accepted


def _section(ref, text):
    shown = _MISSING_TEXT if text is None else text
    return '[context-source ' + _json({'ref': ref}) + ']\n' + shown + '\n[/context-source]\n'


def _checked_exclusions(excluded_refs):
    if not isinstance(excluded_refs, _EXCLUSION_KINDS) or len(excluded_refs) > MAX_CONTEXT_SOURCES:
        raise ValueError('invalid_context_exclusions')
    names = [_ref(name) for name in excluded_refs]
    if len(names) != len({name.casefold() for name in names}):
        raise ValueError('duplicate_context_exclusion')
    return names


def _snapshot_all(plan):
    """Read every source once, then once more, and return (records, rendered sections)."""
    records, pieces, identities, size = [], [], set(), 0
    for entry in plan:
        record, text = _read(entry)
        if record['present']:
            if record['identity'] in identities:
                raise ValueError('duplicate_context_source_identity')
            identities.add(record['identity'])
        records.append(record)
        piece = _section(entry.ref, text)
        size += len(piece.encode('utf-8'))
        if size > MAX_ASSET_BYTES:
            raise _short('rendered_context_too_large')
        pieces.append(piece)
    # A second look at all of them after the full pass: a file read earlier that changed, or an
    # optional one that turned up in between, must not pass as a mixed snapshot.
    for entry, earlier in zip(plan, records):
        if earlier != _read(entry)[0]:
            raise _short('context_source_changed')
    return records, pieces


def capture_context(sources, *, surface: dict, complete_plan: bool, excluded_refs=()) -> dict:
    """Snapshot a host plan with every source byte kept and every absent optional made explicit.

    ``surface`` is an opaque, non-empty canonical-JSON host descriptor; the composing service
    checks its closed schema. Coverage is ``complete`` only if ``complete_plan`` says so, since
    sources being present never lifts unknown coverage.
    """
    count_ok = isinstance(sources, (list, tuple)) and 1 <= len(sources) <= MAX_CONTEXT_SOURCES
    if not count_ok or type(complete_plan) is not bool:
        raise ValueError('invalid_context_plan')
    if not (isinstance(surface, dict) and surface):
        raise ValueError('invalid_context_surface')
    frozen_surface = _frozen(surface)
    if len(_json(frozen_surface).encode('utf-8')) > MAX_PLAN_METADATA_BYTES:
        raise ValueError('invalid_context_surface')
    excluded = _checked_exclusions(excluded_refs)
    plan = _validated_plan(sources, excluded)
    described = [_describe(entry, entry.root) for entry in plan]
    plan_body = dict(
        version=1,
        surface=frozen_surface,
        complete_plan=complete_plan,
        sources=described,
        excluded_refs=sorted(excluded, key=str.casefold),
    )
    if plan_body != redact(plan_body):
        raise _short('credential_bearing_context_plan')
    records, pieces = _snapshot_all(plan)
    content = ''.join(pieces)
    digest = hashlib.sha256(content.encode('utf-8')).hexdigest()
    return dict(
        version=1,
        surface=frozen_surface,
        plan_hash=_hash(plan_body),
        sources=records,
        baseline_context=dict(
            content=content, hash=digest, coverage='complete' if complete_plan else 'unknown'
        ),
    )
