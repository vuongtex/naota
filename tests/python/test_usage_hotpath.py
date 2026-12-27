"""Usage numbers: remembering a model's price never changes an amount, and the index survives a
reader running next to a writer.

    python tests/run.py usage_hotpath     (no network)

Why this exists:
- pricing used to walk the whole price table once per row. Real data showed 53,496 calls for only
  11 models, so the model -> price row answer is remembered. A wrong memory would bill the wrong
  AMOUNT without any error, so every case is compared with a plain scan of the table.
- the page is computed on worker threads at the very moment a scan may be writing. Without WAL each
  side locks the other out and the owner gets "database is locked" as the page opens.
"""

from _paths import SERVER  # noqa: E402  - puts server/ on sys.path (see tests/python/_paths.py)
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-usagehot-'))

from usage_db import UsageStore  # noqa: E402
from usage_pricing import PriceTable  # noqa: E402

FIELDS = ('in', 'out', 'cache_read', 'cache_write')
failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def slow_cost(model, mix, table):
    """The yardstick: longest matching prefix, looked up from scratch. None without a match."""
    if ':free' in model:
        return 0.0
    names = (model, model.rsplit('/', 1)[-1])
    keys = [key for key in table if any(name.startswith(key) for name in names)]
    if not keys:
        return None
    row = table[max(keys, key=len)]
    return sum(tokens * float(row.get(field) or 0) for tokens, field in zip(mix, FIELDS)) / 1e6


# 1. Same answer as the yardstick for every awkward model name, twice (the second is remembered).
table = json.loads((SERVER / 'usage_pricing.json').read_text(encoding='utf-8'))['prices']
table = {key: row for key, row in table.items() if not key.startswith('_')}
check(f'the bundled price table loads ({len(table)} keys)', len(table) > 0)
names = [*table, *(key + '-tail' for key in table), *(key[:-1] for key in table if len(key) > 1)]
names += ['', 'no-such-model', 'claude', 'gpt-5-codex-high', 'x' * 200, 'deepseek/deepseek-r1']
mixes = ((0, 0, 0, 0), (1000, 500, 0, 0), (0, 0, 12345, 6789), (10**9,) * 4)
prices = PriceTable(SERVER / 'usage_pricing.json')
wrong = []
for name in names * 2:
    for mix in mixes:
        found, wanted = prices.cost(name, *mix), slow_cost(name.lower(), mix, table)
        if (found is None) != (wanted is None) or abs((found or 0) - (wanted or 0)) > 1e-9:
            wrong.append((name, found, wanted))
check(f'{len(names)} models x {len(mixes)} amounts agree with a full scan {wrong[:3]}', not wrong)

# 2. A changed price file is picked up without a restart; an empty one prices nothing.
folder = Path(tempfile.mkdtemp(prefix='naota-usagehot-'))
own_file = folder / 'prices.json'


def write_price(amount):
    row = {'claude-': {'in': amount, 'out': 1}} if amount else {}
    own_file.write_text(json.dumps({'prices': row}), encoding='utf-8')
    os.utime(own_file, ns=(time.time_ns(), int(1e18 + (amount or 0) * 1e9)))


own = PriceTable(own_file)
seen = []
for amount in (3.0, 999.0, 3.0, None):
    write_price(amount)
    seen.append(own.cost('claude-opus-5', 1_000_000, 0))
check(f'a new price file changes the amounts at once {seen}', seen == [3.0, 999.0, 3.0, None])

# 3. The table is searched once per model, not once per row.
searches = []
search = own._match
own._match = lambda name: searches.append(name) or search(name)
write_price(5.0)
for index in range(500):
    own.cost(f'claude-{index % 7}', 1, 1)
check(f'500 rows of 7 models search the table 7 times ({len(searches)})', len(searches) == 7)

# 4. A reader keeps opening the index while another thread commits.
store = UsageStore(folder)
with store.reading() as conn:
    mode = conn.execute('PRAGMA journal_mode').fetchone()[0]
check(f'the index uses WAL ({mode})', str(mode).lower() == 'wal')
errors = []


def keep_writing():
    own_store = UsageStore(folder)
    try:
        writing = own_store.connect()
        for index in range(200):
            with own_store.writing(writing) as conn:
                conn.execute(
                    'INSERT INTO file_daily(path,day,provider,source,activity,model,project,'
                    'input,output,cache_read,cache_create) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                    (f'/p/{index}', '2026-07-28', 'claude', 'naota', 'chat', 'm', 'p', 10, 5, 0, 0),
                )
    except Exception as exc:
        errors.append(f'write: {type(exc).__name__}: {exc}')
    finally:
        writing.close()


writer = threading.Thread(target=keep_writing)
writer.start()
try:
    for _ in range(60):
        reader = UsageStore(folder)
        with reader.reading() as conn:
            conn.execute('SELECT count(*) FROM file_daily').fetchone()
        reader.close()
        time.sleep(0.001)
except Exception as exc:
    errors.append(f'read: {type(exc).__name__}: {exc}')
writer.join()
with store.reading() as conn:
    written = conn.execute('SELECT count(*) FROM file_daily').fetchone()[0]
store.close()
check(f'reading while writing never fails {errors[:2]}, {written} rows', not errors and written == 200)

print()
if failures:
    print(f'FAIL {len(failures)}: ' + ', '.join(failures))
    sys.exit(1)
print('ALL PASS')
