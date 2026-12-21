"""How often each skill is really used, recorded in a sidecar file beside the brain.

The file is <brain>/Naota/skill-usage.json, next to Naota/loop-state.json: runtime state stays
apart from the notes and belongs to the server (the same rule as self_improve.py). It is NOT
stored in SKILL.md frontmatter. The brain is a git repository, so each use would make a pointless
commit and clash with files people edit by hand.

The signal only proves one direction. Only the naota_use_skill tool (mcp_hub) raises the count,
while Claude Code also loads skills by itself from the <brain>/.claude/skills mirror without that
tool. So:

- use_count > 0 means the skill was definitely used;
- use_count == 0 proves nothing. Never call such a skill useless, never disable or archive it
  automatically; the stale label is a hint for people, and they decide.

Everything here is best effort. A sidecar that is missing, corrupt or not writable gives an empty
result and work continues; a bad sidecar must never break a skill call.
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

# Days after which a skill with no recorded use is labelled "not seen in use". The margin is wide
# on purpose: a fresh skill may just not have met its trigger yet (an idea taken from Hermes).
SKILL_STALE_AFTER_DAYS = 30
_SECONDS_PER_DAY = 24 * 60 * 60

# Serialises read-modify-write of the sidecar inside this process.
_WRITE_LOCK = threading.Lock()


def usage_path(brain_root) -> Path:
    return Path(brain_root) / 'Naota' / 'skill-usage.json'


def read_usage(brain_root) -> dict:
    """The sidecar as {slug: record}; {} if absent, unreadable or not an object. Never raises."""
    data = {}
    with contextlib.suppress(Exception):
        sidecar = usage_path(brain_root)
        if sidecar.is_file():
            data = json.loads(sidecar.read_text(encoding='utf-8'))
    return data if isinstance(data, dict) else {}


def _write_atomically(target: Path, text: str) -> None:
    """Write to a temp file next to ``target``, fsync, then os.replace it over the target.

    The rename is atomic on one drive. If any step fails the temp file is deleted again.
    """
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


def _uses(record: dict) -> int:
    """use_count of a record; a damaged value such as the text "abc" reads as 0."""
    raw = record.get('use_count', 0) or 0
    try:
        return int(raw)
    except (TypeError, ValueError):
        return 0


def _new_record(now: float, created_by: str) -> dict:
    return dict(
        use_count=0,
        created_at=now,
        created_by=created_by,
        first_used_at=None,
        last_used_at=None,
        pinned=False,
    )


def _count_use(usage: dict, name: str, now: float, created_by: str) -> None:
    record = usage.get(name)
    if not isinstance(record, dict):
        record = _new_record(now, created_by)
    # A broken count starts again from 0 and is rewritten right away, so the record repairs itself.
    record['use_count'] = _uses(record) + 1
    record['last_used_at'] = now
    for field in ('first_used_at', 'created_at'):
        record[field] = record.get(field) or now
    usage[name] = record


def bump(brain_root, slug: str, created_by: str = '') -> None:
    """Record one use of a skill. Best effort: errors are swallowed and only printed to stderr.

    Call it where the mcp_hub _skill handler succeeds, never for an unknown slug.

    This BLOCKS while it holds the lock and reads, writes and fsyncs the file. Called directly
    from an async handler it would stall the event loop, so async code should run it in a thread
    (asyncio.to_thread or run_in_executor).
    """
    name = str(slug or '').strip()
    if not name:
        return
    try:
        now = time.time()
        with _WRITE_LOCK:
            usage = read_usage(brain_root)
            _count_use(usage, name, now, created_by)
            text = json.dumps(usage, ensure_ascii=False, indent=2)
            _write_atomically(usage_path(brain_root), text)
    except Exception as exc:
        print(f'[skill usage] bump {name}: {type(exc).__name__}: {exc}', file=sys.stderr)


def is_stale(rec: dict, skill_md_mtime: float | None, now: float | None = None) -> bool:
    """Pure check: True means "no use seen and old enough". For display, never for disabling.

    - a pinned skill is never stale;
    - a skill with use_count > 0 is never stale, however old last_used_at is (native loads do not
      show up here, so an old last_used_at says nothing about disuse);
    - without created_at (skills older than this feature) the SKILL.md mtime stands in; with
      neither there is nothing to judge, so the answer is False.
    A damaged use_count counts as 0 and the age rule still applies.
    """
    record = rec if isinstance(rec, dict) else {}
    born = record.get('created_at') or skill_md_mtime
    if record.get('pinned') or _uses(record) > 0 or not born:
        return False
    clock = time.time() if now is None else now
    return clock - float(born) > SKILL_STALE_AFTER_DAYS * _SECONDS_PER_DAY
