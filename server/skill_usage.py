"""How often each skill has really been used, stored in a small file beside the brain's notes.

Where it lives: <brain>/Naota/skill-usage.json, next to Naota/loop-state.json. Run-time state is
the server's business and stays out of the notes (self_improve.py keeps the same rule). It is
NOT put in the SKILL.md frontmatter on purpose: the brain is a git repository, so each use would
become a meaningless commit and clash with files the owner edits by hand.

Read the count one way only. It goes up solely through the naota_use_skill tool (mcp_hub), yet
Claude Code may load a skill by itself from the <brain>/.claude/skills mirror without calling
that tool. Therefore:

- use_count > 0 proves the skill ran;
- use_count == 0 proves nothing. Never label such a skill useless, never switch it off or
  archive it automatically; the "stale" flag is a hint for a person to judge.

Every operation is best effort. A missing, corrupt or read-only file gives an empty result and
work continues; this file must never be the reason a skill call fails.
"""

from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

# A skill this many days old with no recorded use gets a flag asking the owner to take a look. The
# flag switches nothing off and deletes nothing. The wait is long because some skills are needed
# once a month or once a selling season, and a use through Claude Code may go uncounted.
SKILL_STALE_AFTER_DAYS = 30
_SECONDS_PER_DAY = 86400

# Serialises read, change and write of the file inside this process.
_FILE_LOCK = threading.Lock()


def usage_path(brain_root) -> Path:
    return Path(brain_root, 'Naota', 'skill-usage.json')


def read_usage(brain_root) -> dict:
    """The file as {slug: record}. Missing, unreadable or not a JSON object gives {}.

    Never raises."""
    found = None
    with contextlib.suppress(Exception):
        path = usage_path(brain_root)
        found = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None
    return found if isinstance(found, dict) else {}


def _replace_file(target: Path, text: str) -> None:
    """Write ``text`` to a temp file in the same folder, fsync, then os.replace it over ``target``.

    The rename is atomic on one drive. If anything goes wrong the temp file is cleaned up and the
    error is passed on."""
    folder = target.parent
    folder.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=str(folder), prefix='.skill-usage-', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(temp_name)
        raise


def _count_of(record: dict) -> int:
    """``use_count`` as an int; junk such as the string "abc" reads as 0."""
    count = 0
    with contextlib.suppress(TypeError, ValueError):
        count = int(record.get('use_count', 0) or 0)
    return count


def _fresh_record(now: float, created_by: str) -> dict:
    return {
        'use_count': 0,
        'created_at': now,
        'created_by': created_by,
        'first_used_at': None,
        'last_used_at': None,
        'pinned': False,
    }


def _record_use(usage: dict, slug: str, now: float, created_by: str) -> None:
    record = usage.get(slug)
    if not isinstance(record, dict):
        record = _fresh_record(now, created_by)
    # A corrupt count starts over from 0 and is saved straight away, so the entry repairs itself.
    record['use_count'] = _count_of(record) + 1
    record['last_used_at'] = now
    if not record.get('first_used_at'):
        record['first_used_at'] = now
    if not record.get('created_at'):
        record['created_at'] = now
    usage[slug] = record


def bump(brain_root, slug: str, created_by: str = '') -> None:
    """Add one use for ``slug``. Best effort: failures are only written to stderr.

    Call it after the mcp_hub _skill handler succeeded, and never for a slug nobody knows.

    This BLOCKS: it reads, writes and fsyncs under a lock. Called straight from async code it
    would stall the event loop, so async callers should send it to a thread (asyncio.to_thread or
    run_in_executor)."""
    name = str(slug or '').strip()
    if not name:
        return
    try:
        moment = time.time()
        with _FILE_LOCK:
            usage = read_usage(brain_root)
            _record_use(usage, name, moment, created_by)
            _replace_file(usage_path(brain_root), json.dumps(usage, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(f'[skill usage] bump {name}: {type(exc).__name__}: {exc}', file=sys.stderr)


def is_stale(rec: dict, skill_md_mtime: float | None, now: float | None = None) -> bool:
    """Pure check: True means "never seen in use and old enough". For display, never a switch.

    - pinned skills are never stale;
    - any use_count > 0 means not stale, however long ago last_used_at was (loads that bypass the
      tool are not counted, so an old last_used_at does not show disuse);
    - when created_at is missing (skills older than this feature) the SKILL.md mtime stands in;
      with neither there is nothing to judge by and the answer is False.
    A corrupt use_count reads as 0 and the age rule decides as normal."""
    record = rec if isinstance(rec, dict) else {}
    born = record.get('created_at') or skill_md_mtime
    never_used = not record.get('pinned') and _count_of(record) <= 0
    clock = time.time() if now is None else now
    limit = SKILL_STALE_AFTER_DAYS * _SECONDS_PER_DAY
    return bool(never_used and born) and clock - float(born) > limit
