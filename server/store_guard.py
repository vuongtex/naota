"""Reading a JSON store so that a later save can never wipe it.

A store that read as "empty" whenever its file was damaged or held by another program was then
saved back almost empty, and everything the owner had in it was gone. Here the three cases are told
apart:

- no file yet: None, start empty;
- damaged (torn by a power cut, hand edited into bad JSON): the file is moved aside next to the
  original, never overwritten, and the store starts empty;
- the file cannot be opened right now (antivirus, a sync tool): StoreLocked after a short wait. The
  owner's data is still there, so nothing may be saved over it. Callers that must show something
  return `Held` or `HeldList`, and their save refuses those.
"""

from __future__ import annotations

import contextlib
import json
import sys
import time
from pathlib import Path

import localefmt

# Waits between reads. The same waits cover a file another program is halfway through writing.
_READ_WAITS_S = (0.03, 0.06, 0.09)


class StoreLocked(OSError):
    """The store exists but cannot be read now, so it must not be written either."""

    def __init__(self, path, cause=''):
        name = Path(path).name
        super().__init__(
            localefmt.chu(
                f'Chưa đọc được file {name} (chương trình khác đang giữ file). '
                'Dữ liệu cũ vẫn còn nguyên, thử lại sau ít phút.',
                f'Cannot read {name} right now (another program is holding it). '
                'Your data is untouched, try again in a few minutes.',
            )
        )
        self.cause = str(cause)


class Held(dict):
    """An empty stand-in for a store that could not be read. Never save it."""


class HeldList(list):
    """The list form of Held."""


def refuse_held(path, data) -> None:
    """Call before saving: raises StoreLocked for data that stands in for an unread store."""
    if isinstance(data, (Held, HeldList)):
        raise StoreLocked(path)


def _is_object(data) -> bool:
    return isinstance(data, dict)


def read_json(path, valid=_is_object, tell: tuple = ()):
    """The parsed store, or None when there is no file or a damaged one was moved aside.

    `valid(data)` says whether the parsed value has the shape of this store. `tell` is
    (Vietnamese name, English name) of what the file holds: with it, moving a damaged file aside
    leaves the owner an inbox note. Raises StoreLocked."""
    path = Path(path)
    problem: Exception = ValueError('unexpected content')
    for wait in (*_READ_WAITS_S, None):
        try:
            data = json.loads(path.read_bytes().decode('utf-8-sig'))
            if data in ({}, []):
                return None  # nothing in it to lose
            if valid(data):
                return data
            problem = ValueError('unexpected content')
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError) as exc:
            problem = exc
        if wait is not None:
            time.sleep(wait)
    if isinstance(problem, OSError):
        print(f'[store] cannot open {path}: {problem}', file=sys.stderr)
        raise StoreLocked(path, problem)
    kept_at = set_aside(path)
    print(
        f'[store] damaged {path}: {type(problem).__name__}: {problem}; kept as {kept_at.name}',
        file=sys.stderr,
    )
    if tell:
        _tell_owner(kept_at, *tell)
    return None


def set_aside(path, ext: str | None = None) -> Path:
    """Move a damaged store to <name>.broken-<time><ext> in the same folder and return that path.
    `ext` defaults to the file's own extension; pass another where a folder scan would pick the
    kept file up again. Raises StoreLocked when it cannot be moved, so it is not overwritten."""
    path = Path(path)
    stamp = int(time.time())
    while True:
        target = path.with_name(f'{path.stem}.broken-{stamp}{path.suffix if ext is None else ext}')
        if not target.exists():
            break
        stamp += 1
    try:
        path.rename(target)
    except OSError as exc:
        raise StoreLocked(path, exc) from exc
    return target


def _tell_owner(kept_at: Path, what_vi: str, what_en: str) -> None:
    text = localefmt.chu(
        f'File {what_vi} bị hỏng nên Naota không đọc được. File cũ KHÔNG bị xoá, đã được cất ở '
        f'{kept_at}. Naota đang bắt đầu lại từ danh sách trống. Muốn lấy lại nội dung cũ, '
        'bạn nhờ Naota đọc file đó.',
        f'The file with your {what_en} is damaged and Naota could not read it. It was NOT deleted, '
        f'it is kept at {kept_at}. Naota now starts from an empty list. To get the old content '
        'back, ask Naota to read that file.',
    )
    title = localefmt.chu(f'File {what_vi} bị hỏng', f'The file with your {what_en} is damaged')
    with contextlib.suppress(Exception):
        import inbox

        inbox.add(
            text, kind='system', title=title, source='store', level='urgent', dedup=str(kept_at)
        )
