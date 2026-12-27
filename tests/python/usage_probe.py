"""What the older usage suites ask the running app: scan now, read the page's numbers, look into the index.

Pointing `usage_store._PATH` at a temporary folder moves the ledger, the index and the marks there;
the raw logs are found through the two environment variables set in _paths.py.
"""
import sqlite3
from contextlib import closing
from unittest.mock import patch

import usage_ledger
import usage_store


def refresh():
    return usage_store.service().scanner.refresh()


def summary(*args, **kwargs):
    return usage_store.service().reports.summary(*args, **kwargs)


def events_file():
    return usage_store._PATH.parent / 'usage-events.jsonl'


def index_file():
    return usage_store._PATH.parent / 'usage_index.db'


def index_rows(sql, *values):
    with closing(sqlite3.connect(index_file())) as connection:
        return connection.execute(sql, values).fetchall()


def restart():
    """Forget everything held in memory, the way a new process would."""
    for service in usage_store._services.values():
        service.close()
    usage_store._services.clear()


def broken_ledger(error):
    """The event file cannot be written while this is active."""
    return patch.object(usage_ledger.TurnLedger, '_append', side_effect=error)
