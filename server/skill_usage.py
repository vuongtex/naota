"""Count of real uses per skill, kept in a sidecar file next to the brain's notes.

The sidecar is <brain>/Naota/skill-usage.json, beside Naota/loop-state.json. Runtime state lives
apart from the notes and is the server's own (the rule self_improve.py follows as well); it is
deliberately NOT written into SKILL.md frontmatter, because the brain is a git repository and
every use would then produce a pointless commit and collide with files people edit by hand.

The count is evidence in one direction only. Just the naota_use_skill tool (mcp_hub) increments
it, while Claude Code can also load a skill on its own from the <brain>/.claude/skills mirror,
bypassing that tool. Hence:

- use_count > 0 means the skill certainly ran;
- use_count == 0 proves nothing. Do not call such a skill useless and do not disable or archive
  it automatically; the stale label only hints to people, who make the call.

All of it is best effort. A sidecar that is absent, damaged or read-only yields an empty result
and the work goes on; a bad sidecar must never make a skill call fail.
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

# A skill with no recorded use gets the "not seen in use" label after this many days. Generous on
# purpose, since a new skill may simply not have hit its trigger yet (an idea borrowed from Hermes).
SKILL_STALE_AFTER_DAYS = 30
_DAY_S = 86400

# Makes the sidecar's read-modify-write one step at a time within this process.
_WRITE_LOCK = threading.Lock()


def usage_path(brain_root) -> Path:
    return Path(brain_root, 'Naota', 'skill-usage.json')


def read_usage(brain_root) -> dict:
    """The sidecar as {slug: record}, or {} when it is missing, unreadable or not an object.

    It never raises."""
    with contextlib.suppress(Exception):
        sidecar = usage_path(brain_root)
        if sidecar.is_file():
            parsed = json.loads(sidecar.read_text(encoding='utf-8'))
            if isinstance(parsed, dict):
                return parsed
    return {}


def _discard(name: str) -> None:
    with contextlib.suppress(OSError):
        os.unlink(name)


def _write_atomically(target: Path, text: str) -> None:
    """Fill a temp file beside ``target``, fsync it, then os.replace it onto the target.

    On a single drive the rename is atomic; when any step fails the temp file is removed."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, scratch = tempfile.mkstemp(
        dir=str(target.parent), prefix='.skill-usage-', suffix='.tmp'
    )
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(scratch, target)
    except Exception:
        _discard(scratch)
        raise


def _uses(record: dict) -> int:
    """The record's use_count; a damaged value like the text "abc" counts as 0."""
    value = record.get('use_count', 0) or 0
    with contextlib.suppress(TypeError, ValueError):
        return int(value)
    return 0


def _count_use(usage: dict, name: str, now: float, created_by: str) -> None:
    entry = usage.get(name)
    if not isinstance(entry, dict):
        entry = {
            'use_count': 0,
            'created_at': now,
            'created_by': created_by,
            'first_used_at': None,
            'last_used_at': None,
            'pinned': False,
        }
    # A damaged count restarts at 0 and is written back at once, so the entry heals itself.
    entry['use_count'] = _uses(entry) + 1
    entry['last_used_at'] = now
    entry['first_used_at'] = entry.get('first_used_at') or now
    entry['created_at'] = entry.get('created_at') or now
    usage[name] = entry


def bump(brain_root, slug: str, created_by: str = '') -> None:
    """Record a single use of a skill. Best effort: a failure is only reported on stderr.

    Call it where the mcp_hub _skill handler has succeeded, never for a slug nobody knows.

    It BLOCKS while holding the lock to read, write and fsync the file. Run straight from an async
    handler it would freeze the event loop, so async callers should push it onto a thread
    (asyncio.to_thread or run_in_executor)."""
    name = str(slug or '').strip()
    if name:
        try:
            now = time.time()
            with _WRITE_LOCK:
                usage = read_usage(brain_root)
                _count_use(usage, name, now, created_by)
                payload = json.dumps(usage, ensure_ascii=False, indent=2)
                _write_atomically(usage_path(brain_root), payload)
        except Exception as exc:
            print(f'[skill usage] bump {name}: {type(exc).__name__}: {exc}', file=sys.stderr)


def is_stale(rec: dict, skill_md_mtime: float | None, now: float | None = None) -> bool:
    """Pure test: True means "no use seen and old enough". It feeds the display, never a switch.

    - a pinned skill is never stale;
    - a skill whose use_count > 0 is never stale however old last_used_at is (native loads are not
      counted here, so an old last_used_at says nothing about disuse);
    - with no created_at (skills that predate this feature) the SKILL.md mtime is used instead;
      with neither there is nothing to go on and the answer is False.
    A damaged use_count reads as 0 and the age rule applies as usual."""
    entry = rec if isinstance(rec, dict) else {}
    since = entry.get('created_at') or skill_md_mtime
    stale = False
    if not entry.get('pinned') and _uses(entry) <= 0 and since:
        reference = time.time() if now is None else now
        stale = reference - float(since) > SKILL_STALE_AFTER_DAYS * _DAY_S
    return stale
