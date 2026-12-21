"""usage_index: caching the price lookup never changes an amount, and sqlite survives a reader
running next to a writer.

    python tests/run.py usage_hotpath     (no network)

Why this exists:
- estimate_cost used to scan the full price table once per usage row. Real data showed 53,496
  calls and 321,009 startswith checks across three summary+insights passes, while only 11 models
  and 6 price keys were involved. The model -> price key answer is now remembered.
- summary/insights run inside asyncio.to_thread, i.e. at the same moment refresh() may be
  writing. Without WAL each side locks the other out and the owner gets "database is locked"
  right as the Usage page opens.

A wrong cache would bill the wrong AMOUNT without any error, so every case below is checked
against a plain re-implementation of the original scan.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see tests/python/_paths.py)
import contextlib
import os
import sys
import tempfile
import threading
import time

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-usagehot-'))

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import usage_index as u  # noqa: E402
import usage_parsers as up  # noqa: E402

failures = []

# Event field -> price field, in the order the original code added them up.
PRICED = (
    ('input', 'in'),
    ('output', 'out'),
    ('cache_read', 'cache_read'),
    ('cache_create', 'cache_write'),
)


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def reference_cost(event, price_table):
    """Cost computed the slow way the code worked before the cache: the yardstick."""
    model = event.get('model') or ''
    longest = max((key for key in price_table if model.startswith(key)), key=len, default='')
    # No usable key (an empty one included) leaves an empty rate card, so the cost is 0.0.
    rate = price_table[longest] if longest else {}
    parts = (int(event.get(field) or 0) * float(rate.get(price) or 0) for field, price in PRICED)
    return sum(parts) / 1_000_000.0


def token_event(model, input_tokens, output_tokens, cache_read=0, cache_create=0):
    return {
        'model': model,
        'input': input_tokens,
        'output': output_tokens,
        'cache_read': cache_read,
        'cache_create': cache_create,
    }


# 0. The bundled price table loads at all.
price_table = up.load_prices()
check(f'đọc được bảng giá ({len(price_table)} khoá)', len(price_table) > 0)

# 1. Same answer as the yardstick for every awkward model name.
ODD_MODEL_NAMES = [
    '',
    'khong-ton-tai',
    'claude',
    'claude-opus-5',
    'claude-opus-5-20260101',
    'gpt',
    'gpt-5-codex',
    'gpt-5-codex-high',
    'x' * 200,
]
# Keys that are prefixes of each other are the easy place for a cache to slip: the LONGEST wins.
with_suffix = [key + '-hau-to' for key in price_table]
one_char_short = [key[:-1] for key in price_table if len(key) > 1]
models_to_try = sorted(price_table) + ODD_MODEL_NAMES + with_suffix + one_char_short
TOKEN_MIXES = ((0, 0, 0, 0), (1000, 500, 0, 0), (0, 0, 12345, 6789), (10**9, 10**9, 10**9, 10**9))

mismatched = [
    model
    for model in models_to_try
    for mix in TOKEN_MIXES
    if up.estimate_cost(token_event(model, *mix), price_table)
    != reference_cost(token_event(model, *mix), price_table)
]
check(
    f'đối chiếu {len(models_to_try)} model x 4 mức token: khớp tuyệt đối'
    + (f' (LỆCH: {mismatched[:4]})' if mismatched else ''),
    not mismatched,
)

# 2. Handing over another table must drop the remembered keys, and going back must still work.
cheap_table = {'claude-': {'in': 3.0, 'out': 15.0}}
pricey_table = {'claude-': {'in': 999.0, 'out': 999.0}}
one_million_in = {'model': 'claude-opus-5', 'input': 1_000_000, 'output': 0}
cost_in_cheap = up.estimate_cost(one_million_in, cheap_table)
cost_in_pricey = up.estimate_cost(one_million_in, pricey_table)
check('đổi bảng giá thì tính lại theo bảng MỚI', cost_in_cheap == 3.0 and cost_in_pricey == 999.0)
check('quay lại bảng cũ vẫn ra giá cũ', up.estimate_cost(one_million_in, cheap_table) == 3.0)

# 3. Nothing priced means nothing billed, and no exception.
check('bảng giá rỗng thì chi phí = 0', up.estimate_cost(one_million_in, {}) == 0.0)


# 4. Prove the scan is skipped by counting how many times the table is iterated.
class IterationCountingDict(dict):
    def __init__(self, *args):
        super().__init__(*args)
        self.scans = 0

    def __iter__(self):
        self.scans += 1
        return super().__iter__()


counted_table = IterationCountingDict(
    {'claude-': {'in': 3.0, 'out': 15.0}, 'gpt-': {'in': 1.0, 'out': 2.0}}
)


def scans_while_pricing(model_names):
    counted_table.scans = 0
    for model in model_names:
        up.estimate_cost({'model': model, 'input': 1, 'output': 1}, counted_table)
    return counted_table.scans


same_model_scans = scans_while_pricing(['claude-opus-5'] * 500)
check(
    f'500 lần tính cùng model chỉ quét bảng giá 1 lần (đếm {same_model_scans})',
    same_model_scans == 1,
)
seven_model_scans = scans_while_pricing([f'model-{n % 7}' for n in range(500)])
check(
    f'7 model phân biệt chỉ quét 7 lần dù gọi 500 lần (đếm {seven_model_scans})',
    seven_model_scans == 7,
)

# 5. sqlite: a reader opening connections while another thread keeps committing, the way
# to_thread next to refresh() behaves.
u.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
probe = u._connect()
journal_mode = probe.execute('PRAGMA journal_mode').fetchone()[0]
probe.close()
check(f'kho usage bật WAL (đang là {journal_mode})', str(journal_mode).lower() == 'wal')

INSERT_ROW = (
    'INSERT INTO file_daily(path,day,provider,source,activity,model,project,'
    'input,output,cache_read,cache_create) VALUES(?,?,?,?,?,?,?,?,?,?,?)'
)
ROW_TAIL = ('2026-07-28', 'claude', 'naota', 'chat', 'claude-opus-5', 'prj', 10, 5, 0, 0)
errors = []


def keep_writing():
    rows = [(f'/p/{n}',) + ROW_TAIL for n in range(200)]
    try:
        writer = u._connect()
        for row in rows:
            writer.execute(INSERT_ROW, row)
            writer.commit()
        writer.close()
    except Exception as exc:
        errors.append(f'ghi: {type(exc).__name__}: {exc}')


def keep_reading(passes):
    try:
        for _ in range(passes):
            reader = u._connect()
            reader.execute('SELECT count(*) FROM file_daily').fetchone()
            reader.close()
            time.sleep(0.001)
    except Exception as exc:
        errors.append(f'đọc: {type(exc).__name__}: {exc}')


writer_thread = threading.Thread(target=keep_writing)
writer_thread.start()
keep_reading(60)
writer_thread.join()
check(
    "đọc song song lúc đang ghi: không 'database is locked'"
    + (f' ({errors[:2]})' if errors else ''),
    not errors,
)

print()
if failures:
    print(f'FAIL {len(failures)} test: ' + ', '.join(failures))
    sys.exit(1)
print('TẤT CẢ PASS')
