"""Keep one pre-upgrade copy of a store before team chat adds its columns (team-chat-design, section 18).

`task_store.TaskStore` (the `team` lane column on `tasks`) and `sessions.SessionStore` (the sender
column on `messages`) call `snapshot_once` BEFORE they connect and migrate. The first time new code
meets an old store (the table is there, the marker is not) the whole file is copied to
`<name>.pre-<tag>` through SQLite's backup API, which also picks up pages still waiting in the WAL.
A copy that already exists is never overwritten, and a brand new store is never copied."""

from __future__ import annotations

import os, sqlite3, sys  # noqa: E401
from contextlib import closing
from pathlib import Path
from typing import Callable, Optional

SNAPSHOT_SUFFIX = '.pre-team-chat'


def _worth_copying(store: Path, backup: Path) -> bool:
    """A copy is only made once, and only of a store file that has some content."""
    return not backup.exists() and store.is_file() and store.stat().st_size > 0


def _snapshot_if(path, suffix: str, is_old: Callable, label: str) -> Optional[Path]:
    """Copy `path` to `<name><suffix>` when `is_old(connection)` says so.

    Any failure is printed and swallowed: opening the store matters more than the copy."""
    store = Path(path)
    backup = store.with_name(f'{store.name}{suffix}')
    made = None
    try:
        if _worth_copying(store, backup):
            with closing(sqlite3.connect(str(store), timeout=10)) as live:
                if is_old(live):
                    staging = backup.with_name(f'{backup.name}.tmp')
                    with closing(sqlite3.connect(str(staging))) as copy:
                        live.backup(copy)
                    os.replace(staging, backup)
                    made = backup
    except Exception as exc:  # noqa: BLE001 - a lost snapshot beats a store that will not open
        detail = f'{store.name}: {type(exc).__name__}: {exc}'
        print(f'[{label}] không chụp được {detail}', file=sys.stderr)
        made = None
    return made


def snapshot_once(
    path: Path, table: str, marker_column: str, suffix: str = SNAPSHOT_SUFFIX
) -> Optional[Path]:
    """Snapshot `path` when `table` exists but has no `marker_column` yet.

    Returns the new copy or None. The default suffix is `SNAPSHOT_SUFFIX`; T2 passes its own for
    `team.sqlite3` (the new reaction column)."""

    def column_missing(db) -> bool:
        names = {info[1] for info in db.execute(f'PRAGMA table_info({table})').fetchall()}
        return marker_column not in names if names else False

    return _snapshot_if(path, suffix, column_missing, 'team migration')


def snapshot_before_table(
    path: Path, base_table: str, marker_table: str, suffix: str
) -> Optional[Path]:
    """Snapshot `path` when `base_table` exists and `marker_table` does not yet.

    T2 uses it for `conversations.db` (table `dm_reactions`); the rules match `snapshot_once`."""

    def table_missing(db) -> bool:
        rows = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        present = {name for (name,) in rows}
        return base_table in present and marker_table not in present

    return _snapshot_if(path, suffix, table_missing, 'migration')
