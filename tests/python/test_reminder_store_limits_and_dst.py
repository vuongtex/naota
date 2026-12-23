"""Two quiet ways a schedule went wrong: the size cap of the store, and the night clocks go back.

Run:
    python tests/python/test_reminder_store_limits_and_dst.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import os, tempfile
from datetime import datetime, timedelta, tzinfo

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-reminder-limits-state-')

import cron_util, reminders  # noqa: E402,E401

failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


# ---- the cap of stored records ----
cap = reminders._KEEP_MAX


def record(n, status):
    return {'id': f'{status}{n}', 'status': status, 'created_at': n}


crowded = {'reminders': [record(n, 'pending') for n in range(cap + 20)]}
reminders.RemindersFeature._trim(crowded)
expect('a live reminder is never dropped', len(crowded['reminders']) == cap + 20)

old = {'reminders': [record(n, 'done') for n in range(cap)] + [record(cap, 'paused')]}
reminders.RemindersFeature._trim(old)
ids = {r['id'] for r in old['reminders']}
expect('the store stays at its cap', len(ids) == cap)
expect('the oldest finished one goes, the newest stays', 'done0' not in ids and f'done{cap - 1}' in ids and f'paused{cap}' in ids)


# ---- clocks going back ----
class NewYork(tzinfo):
    """US Eastern on 1 Nov 2026 only (this machine may have no timezone database)."""

    turn = datetime(2026, 11, 1, 1)

    def utcoffset(self, moment):
        wall = moment.replace(tzinfo=None, fold=0)
        summer = wall < self.turn or (wall < self.turn + timedelta(hours=1) and not moment.fold)
        return timedelta(hours=-4 if summer else -5)

    def dst(self, moment):
        return self.utcoffset(moment) + timedelta(hours=5)

    def tzname(self, moment):
        return 'ET'

    def fromutc(self, moment):
        wall = moment.replace(tzinfo=None)
        if wall < datetime(2026, 11, 1, 6):
            return (wall - timedelta(hours=4)).replace(tzinfo=self)
        local = wall - timedelta(hours=5)
        return local.replace(tzinfo=self, fold=int(local < datetime(2026, 11, 1, 2)))


zone = NewYork()
start = datetime(2026, 11, 1, 0, 50, tzinfo=zone).timestamp()
moment, gaps = start, []
for _ in range(6):
    following = cron_util.cron_next('*/30 * * * *', moment, zone)
    gaps.append(round((following - moment) / 60))
    moment = max(following, moment + 60)
second_pass = datetime(2026, 11, 1, 1, 5, tzinfo=zone, fold=1).timestamp()
expect('the next run is always later than now', min(gaps) > 0 and cron_util.cron_next('*/30 * * * *', second_pass, zone) > second_pass, gaps)
expect('a daily job runs once that night', cron_util.cron_next('30 1 * * *', second_pass, zone) - second_pass > 20 * 3600)

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
