"""Reading Zalo messages saved on this machine never uses up the calls left for sending.

    python tests/run.py zalo_saved_reads_limit
"""

from _paths import SERVER  # noqa: E402,F401
import asyncio

import mcp_catalog
import mcp_client
import mcp_hub

_errors = []


def check(name, ok):
    print(('OK  ' if ok else 'FAIL') + ' ' + name)
    if not ok:
        _errors.append(name)


async def _answer(route, fn, args):
    return 'ok'


mcp_client.call_route = _answer
mcp_hub._audit_append = lambda record: None
loop = asyncio.new_event_loop()  # one for all 270 calls: opening that many can stall on Windows
CONN = {'id': 'zalo-test', 'connector_id': 'zalo', 'label': 'Zalo', 'perm': 'full'}
connector = mcp_catalog.get(CONN['connector_id'])
limits = connector['rate_limit']


def call(tool, args=None):
    entry = {'conn': CONN, 'tool': tool, 'spec': {}}
    return loop.run_until_complete(mcp_hub._guard(entry, 'fn', 'full')(args or {}))


def allowed(tool, times):
    return sum(not call(tool, {'n': n}).startswith('ERROR') for n in range(times))


# zalo_send_typing: a send that writes no ledger of its own.
check('40 reads of saved history go through', allowed('zalo_get_history', 40) == 40)
check('all sending calls are still there', allowed('zalo_send_typing', 25) == limits['calls_per_min'])
check('sending used up, reading goes on', allowed('zalo_search_history', 5) == 5)
check('a read that asks Zalo shares the sending limit', allowed('zalo_get_labels', 1) == 0)
check(
    'saved reads have a limit of their own',
    allowed('zalo_list_threads', 200) == limits['saved_reads_per_min'] - 45,
)
check('every saved read is a read', set(limits['saved_reads']) <= set(connector['tool_meta']['read']))
mcp_hub.forget_rate(CONN['id'])
check('a deleted connection leaves no counter', not [k for k in mcp_hub._rate if 'zalo-test' in k])

raise SystemExit(1 if _errors else 0)
