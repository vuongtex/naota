"""Disk work must not hold the event loop that Naota's users are waiting on (performance stage 3).

Owners noticed it as pages and chat switches that would "delay mấy giây". Every page, chat turn,
hub call and background job runs on ONE asyncio loop, so a SQLite or file call made straight
inside an `async def` freezes every click until it returns (one Kanban dispatcher call took 0.3 to
1.2 s). Stages 0 and 3 pushed the known offenders onto worker threads, taking 347 call sites down
to 218; this test keeps it from creeping back up.

tools/loop_audit.py counts, per module, the blocking calls that sit directly in an `async def`.
When a module goes over its entry in loop_blocking_budget.json, this test fails and lists the new
call sites. The fix is to run the work in a thread (`await asyncio.to_thread(fn, ...)`) or, for a
route that never awaits anything, to make it a plain `def` so FastAPI runs it in its thread pool.
Going BELOW budget is fine; lock the gain in with
`python tests/python/test_loop_blocking_budget.py --update`.

Run it with `python tests/run.py loop_blocking_budget`.
"""

from _paths import ROOT  # noqa: E402
import ast
import importlib
import json
import sys

sys.path.insert(0, str(ROOT / 'tools'))
loop_audit = importlib.import_module('loop_audit')

BUDGET_FILE = ROOT / 'tests' / 'python' / 'loop_blocking_budget.json'
# The total stage 3 ended at; the budget may only get smaller from here on.
STAGE_3_TOTAL = 218
FIX_HINT = (
    '  New blocking work inside an async function. Hand it to a thread or make the route a '
    'plain def:\n'
)
# Four blocking calls: the two made right in the coroutine have to be counted; the one passed to
# to_thread and the one inside a nested def handed to an executor must not be.
SAMPLE_HANDLER = """
async def save_note(store, note):
    store.save_draft(note.stem)
    note.write_text('draft')
    rows = await asyncio.to_thread(store.list_drafts, note.stem)
    def archive():
        return note.read_bytes()
    return rows, await asyncio.get_running_loop().run_in_executor(None, archive)
"""
LONG_DASHES = (chr(0x2014), chr(0x2013))
DASH_FREE_FILES = ('tools/loop_audit.py', 'tests/python/test_loop_blocking_budget.py')

failures = []


def check(label, passed, detail=''):
    tail = f'\n{detail}' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + tail)
    if not passed:
        failures.append(label)


def write_budget(counts):
    """Store `counts` as the new budget and say how much was recorded.

    The file groups modules by how many blocking calls they may keep, heaviest first, so the
    worst offenders are the first line anyone reads.
    """
    groups = {}
    for module, count in counts.items():
        groups.setdefault(count, []).append(module)
    rows = [
        f'"{count}": ' + json.dumps(sorted(groups[count]), separators=(', ', ': '))
        for count in sorted(groups, reverse=True)
    ]
    BUDGET_FILE.write_text('{\n' + ',\n'.join(rows) + '\n}\n', encoding='utf-8', newline='\n')
    print(
        f'recorded {sum(counts.values())} call sites in {len(counts)} modules -> {BUDGET_FILE.name}'
    )


def site_listing(sites, module):
    return '\n'.join(
        f'    server/{module}:{line} {function}: {call}'
        for line, function, call in sites.get(module, [])
    )


def check_each_module(sites, counts, budget):
    for module, count in sorted(counts.items()):
        limit = budget.get(module, 0)
        check(
            f'{module}: {count} blocking calls on the event loop (budget {limit})',
            count <= limit,
            FIX_HINT + site_listing(sites, module),
        )


def report_unlocked_gains(counts, budget):
    """Mention modules now under budget, so someone remembers to run --update."""
    gains = sorted(
        (module, allowed, counts.get(module, 0))
        for module, allowed in budget.items()
        if counts.get(module, 0) < allowed
    )
    if gains:
        listed = ', '.join(f'{module} ({old} -> {new})' for module, old, new in gains)
        print(
            'note: fewer than the budget in ' + listed + ': run with --update to lock the gain in'
        )


def check_audit_rules():
    handler = ast.parse(SAMPLE_HANDLER).body[0]
    counted = [call for _line, call in loop_audit.blocking_calls(handler)]
    check(
        'the audit counts direct blocking calls and nothing handed to a thread',
        counted == ['store.save_draft', 'note.write_text'],
        counted,
    )


sites = loop_audit.audit()
counts = loop_audit.counts(sites)

if '--update' in sys.argv:
    write_budget(counts)
    raise SystemExit(0)

def read_budget():
    """The budget as {module: allowed calls}, undoing the grouping write_budget() applies."""
    grouped = json.loads(BUDGET_FILE.read_text(encoding='utf-8'))
    return {module: int(count) for count, modules in grouped.items() for module in modules}


budget = read_budget()
check_each_module(sites, counts, budget)
report_unlocked_gains(counts, budget)
check(
    'the budget only ever goes down from the stage 3 level (218)',
    sum(budget.values()) <= STAGE_3_TOTAL,
    sum(budget.values()),
)
check_audit_rules()
for relative in DASH_FREE_FILES:
    text = (ROOT / relative).read_text(encoding='utf-8')
    check(f'{relative} has no long dash', not any(dash in text for dash in LONG_DASHES))

print()
print(f'FAIL - {len(failures)} check(s)' if failures else 'PASS - test_loop_blocking_budget')
raise SystemExit(1 if failures else 0)
