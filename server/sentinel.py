"""Read-only health check that folds scattered failures into a short list of issues.

The owner runs it to answer one question: what is going wrong today, and what should be fixed first?
The most frequent issue comes first, with a few examples of the jobs it hit. One expired sign-in may
stop a Kanban job, a reminder and a loop on the same morning; here that is a single line, because
errors are compared by their text with ids and numbers masked.

There are two ways to run it: `GET /sentinel/scan` inside the server, and `python tools/sentinel.py`
from a terminal. The second works even when the server is down, because this module loads no server
code (only the text rules of secret_redact) and gets every folder as an argument.

A store that exists but cannot be read is an issue of its own, never silence, and keys that an
error text quotes are masked.

What it reads: blocked or failed Kanban jobs, reminders that errored, loops in trouble, failed
webhook runs, and the number of incidents still open. It changes none of them: SQLite files are
opened read-only, JSON files are only read, and no model is called.
"""

from __future__ import annotations

import json
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import Iterable, Iterator, Optional

from secret_redact import redact_secrets

WINDOW_S = 24 * 3600
EXAMPLES_PER_ISSUE = 3
SIGNATURE_CHARS = 140

_VOLATILE_ID = re.compile(r'\b(?:[0-9a-f]{8,}|[A-Za-z]+_[0-9a-f]{6,})\b', re.I)
_DIGITS = re.compile(r'\d+')
_WHITESPACE = re.compile(r'\s+')

_KANBAN_QUERY = (
    'SELECT id, brain_root, title, block_kind, block_reason, updated_at FROM tasks '
    "WHERE status IN ('blocked', 'failed') AND updated_at >= ? "
    # Waiting for the owner, a plan limit, or a failed acceptance check are not faults.
    "AND block_kind NOT IN ('needs_input', 'limit', 'acceptance_failed')"
)
_LIVE_INCIDENT = ('open', 'retrying', 'needs_you')
_EXAMPLE_FIELDS = ('source', 'ref', 'brain', 'title', 'at')


def signature(error: str) -> str:
    """Grouping key for an error: first line, ids and numbers masked, lower case, trimmed."""
    first_line = (str(error or '').strip().splitlines() or [''])[0]
    masked = _DIGITS.sub('#', _VOLATILE_ID.sub('*', first_line))
    return _WHITESPACE.sub(' ', masked).strip().lower()[:SIGNATURE_CHARS] or '(no error text)'


def _load_json(path: Path) -> Optional[object]:
    """Parsed content of a JSON file; None when it cannot be read or parsed."""
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _rows(data, key: str) -> list:
    rows = data.get(key) if isinstance(data, dict) else None
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _list_in(path: Path, key: str) -> list:
    """The objects of `data[key]` in a JSON file, or [] when there are none to read."""
    return _rows(_load_json(path), key)


def _number(value) -> float:
    """A time or a count kept by any version of Naota; 0 for text that is not a number."""
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _failure(source, ref, brain, title, error, at) -> dict:
    return dict(source=source, ref=ref, brain=brain, title=title, error=error, at=_number(at))


def _open_kanban(db_file: Path):
    return closing(sqlite3.connect(f'file:{db_file}?mode=ro', uri=True, timeout=2))


def _why_unreadable(path: Path) -> str:
    """What is wrong with a store file that exists; '' for a good or a missing one."""
    if not path.exists():
        return ''
    try:
        if path.suffix != '.json':
            with _open_kanban(path) as db:
                db.execute(_KANBAN_QUERY, (0,)).fetchone()
        elif not isinstance(json.loads(path.read_text(encoding='utf-8')), dict):
            return 'unexpected content'
    except (OSError, ValueError, sqlite3.Error) as exc:
        return f'{type(exc).__name__}: {exc}'
    return ''


def broken_stores(state_dir: Path, brains: Iterable[Path], now: float) -> list[dict]:
    """Stores the rest of this scan could not look into."""
    shared = Path(state_dir)
    stores = [('', shared / name) for name in ('kanban.sqlite3', 'webhooks.json', 'incidents.json')]
    for brain in brains:
        folder = Path(brain) / 'Naota'
        stores += [(str(brain), folder / name) for name in ('reminders.json', 'loop-state.json')]
    found = []
    for brain, path in stores:
        problem = _why_unreadable(path)
        if problem:
            error = f'{path.name}: {problem}'
            found.append(_failure('store', path.name, brain, path.name, error, now))
    return found


def kanban_failures(state_dir: Path, since: float) -> list[dict]:
    """Kanban jobs blocked or failed for a real fault since `since`."""
    db_file = Path(state_dir) / 'kanban.sqlite3'
    if not db_file.exists():
        return []
    try:
        with _open_kanban(db_file) as db:
            rows = db.execute(_KANBAN_QUERY, (since,)).fetchall()
    except sqlite3.Error:
        return []
    found = []
    for task_id, brain, title, kind, reason, updated in rows:
        found.append(_failure('kanban', task_id, brain, title, reason or kind or '', updated))
    return found


def _errored_reminders(brain, since: float) -> Iterator[dict]:
    for reminder in _list_in(Path(brain) / 'Naota' / 'reminders.json', 'reminders'):
        # The error check comes first: a reminder that never failed may have no fired_at at all.
        if reminder.get('error'):
            fired = _number(reminder.get('fired_at'))
            if fired >= since:
                label = reminder.get('label') or str(reminder.get('text') or '')[:80]
                yield _failure(
                    'reminder', reminder.get('id'), str(brain), label, reminder.get('error'), fired
                )


def reminder_failures(brains: Iterable[Path], since: float) -> list[dict]:
    return [hit for brain in brains for hit in _errored_reminders(brain, since)]


def _loop_error(state: dict) -> str:
    return state.get('auto_paused_reason') or state.get('last_summary') or 'loop failed'


def _is_troubled(state: dict) -> bool:
    """A loop that paused itself, or one whose last runs failed in a row."""
    return bool(state.get('auto_paused_reason') or _number(state.get('fail_streak')) > 0)


def loop_failures(brains: Iterable[Path]) -> list[dict]:
    found = []
    for brain in brains:
        states = _load_json(Path(brain) / 'Naota' / 'loop-state.json')
        if isinstance(states, dict):
            found.extend(
                _failure('loop', slug, str(brain), slug, _loop_error(st), st.get('last_run'))
                for slug, st in states.items()
                if isinstance(st, dict) and _is_troubled(st)
            )
    return found


def webhook_failures(state_dir: Path, since: float) -> list[dict]:
    found = []
    for hook in _list_in(Path(state_dir) / 'webhooks.json', 'hooks'):
        for attempt in _rows(hook, 'history'):
            failed_recently = (
                attempt.get('status') == 'failed' and _number(attempt.get('at')) >= since
            )
            if failed_recently:
                found.append(
                    _failure(
                        'webhook',
                        hook.get('id'),
                        hook.get('brain', ''),
                        hook.get('name', ''),
                        attempt.get('result', ''),
                        attempt.get('at'),
                    )
                )
    return found


def open_incidents(state_dir: Path) -> list[dict]:
    """Incidents still waiting on a retry or on the owner."""
    live = []
    for incident in _list_in(Path(state_dir) / 'incidents.json', 'incidents'):
        if incident.get('status') in _LIVE_INCIDENT:
            live.append(incident)
    return live


def _masked(text) -> str:
    return redact_secrets(str(text or ''))


def _group(failures: list[dict]) -> list[dict]:
    """Fold failures by signature; most frequent first, then most recent."""
    issues: dict = {}
    for raw in failures:
        # Before grouping and cutting: half a key would no longer look like one.
        failure = dict(raw, error=_masked(raw['error']), title=_masked(raw['title']))
        key = signature(failure['error'])
        when = failure['at']
        bucket = issues.setdefault(
            key,
            {
                'signature': key,
                'count': 0,
                'sources': set(),
                'examples': [],
                'first_at': when,
                'last_at': when,
                'error': str(failure['error'])[:300],
            },
        )
        bucket['count'] += 1
        bucket['sources'].add(failure['source'])
        bucket['first_at'] = min(bucket['first_at'], when)
        bucket['last_at'] = max(bucket['last_at'], when)
        if len(bucket['examples']) < EXAMPLES_PER_ISSUE:
            bucket['examples'].append({name: failure[name] for name in _EXAMPLE_FIELDS})
    for bucket in issues.values():
        bucket['sources'] = sorted(bucket['sources'])
    return sorted(issues.values(), key=lambda b: (-b['count'], -b['last_at']))


def scan(
    state_dir: Path, brains: Iterable[Path], now: Optional[float] = None, window_s: float = WINDOW_S
) -> dict:
    """Run one scan: {"scanned_at", "window_h", "issues", "counts", "incidents"}."""
    moment = float(now) if now is not None else time.time()
    since = moment - window_s
    folders = [Path(entry) for entry in brains]
    failures = broken_stores(state_dir, folders, moment)
    failures += kanban_failures(state_dir, since)
    failures += reminder_failures(folders, since)
    failures += loop_failures(folders)
    failures += webhook_failures(state_dir, since)
    report = {
        'scanned_at': moment,
        'window_h': round(window_s / 3600, 1),
        'issues': _group(failures),
        'counts': dict(Counter(failure['source'] for failure in failures)),
    }
    report['incidents'] = len(open_incidents(state_dir))
    return report


def to_markdown(report: dict) -> str:
    """The scan as a short Markdown note for people."""
    when = time.localtime(report['scanned_at'])
    lines = ['# Naota health scan (%s)' % time.strftime('%Y-%m-%d %H:%M', when), '']
    if not report['issues']:
        lines.append('No failures in the last %s hours.' % (report['window_h'],))
    for issue in report['issues']:
        origin = ', '.join(issue['sources'])
        lines.append('- **%sx** [%s] %s' % (issue['count'], origin, issue['error']))
        for sample in issue['examples']:
            lines.append('  - %s %s: %s' % (sample['source'], sample['ref'], sample['title']))
    if report.get('incidents'):
        lines += ['', 'Open incidents: %s' % (report['incidents'],)]
    return '\n'.join(lines) + '\n'
