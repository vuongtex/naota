"""A connector tool runs without the owner's approval only when it really looks like a read.

    python tests/python/test_team_gate_named_reads.py       (no network)

In a team set to "needs approval", reads run at once and anything else waits. A name starting with
"get" or "list" used to be enough proof. Ordinary read tools must keep running without a card.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-named-reads-')

import mcp_client  # noqa: E402
import mcp_hub  # noqa: E402
import team_approval  # noqa: E402
import team_gate  # noqa: E402
import turn_context  # noqa: E402

failures = []


def check(label, passed, note=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{note}]' if note and not passed else ''))
    if not passed:
        failures.append(label)


# Names of real read tools (Gmail, Calendar, Drive, Sheets, Meta Ads, GitHub, GitLab, POS).
READS = """get_thread search_threads list_labels list_drafts get_draft download_gmail_attachment
list_events suggest_time get_file_metadata get_file_permissions read_file_content list_shared_drives
download_file_content get_values get_spreadsheet get_order list_orders get_order_updates list_posts
get_post_comments list_sent_messages get_notification_settings list_merge_requests get_pull_request
get_workflow_run list_deployments get_payment_link list_transactions get_terms_and_conditions
get_name_and_email search_files_and_folders getThread listLabels searchOrders getthread view_report
count_messages lookup_customer describe_table query_database export_report find_contacts
get_change_set list_invites get_start_time get_block list_archived_projects""".split()
ACTIONS = """get_and_delete list_and_purge fetch_then_send getAndDelete searchAndReplace
search_and_replace find_and_update get_or_create get_or_create_contact read_and_mark getandsend
get_send_message list_delete_all view_and_share fetch_and_post lookup_and_charge
get_thread_and_reply""".split()


def native(tool, args=None):
    return team_gate.classify_native(f'mcp__some_connector__{tool}', args or {}, [])


for tool in READS:
    check(f'{tool} runs without a card', native(tool) == 'free')
for tool in ACTIONS:
    check(f'{tool} waits for the owner', native(tool) == 'outside')
for tool in ('send_message', 'create_event', 'trash_thread', 'sync'):
    check(f'{tool} still waits', native(tool) == 'outside')

# The arguments can turn a read tool into an action.
ACTING_ARGS = (
    ('fetch_url', {'url': 'https://x.test/a', 'method': 'POST'}),
    ('query_items', {'action': 'delete', 'id': 4}),
    ('query_database', {'query': 'delete from orders where id = 4'}),
    ('query_database', {'sql': 'WITH x AS (SELECT 1) UPDATE orders SET paid = 1'}),
    ('query_graph', {'query': 'mutation { orderCancel(id: 4) { id } }'}),
)
READING_ARGS = (
    ('fetch_url', {'url': 'https://x.test/a', 'method': 'GET'}),
    ('query_items', {'action': 'list'}),
    ('query_database', {'query': 'select * from orders where note = 1'}),
    ('search_threads', {'query': 'please update the order and delete the draft'}),
    ('search_files', {'query': 'how to insert a picture'}),
)
for tool, args in ACTING_ARGS:
    check(f'{tool} {args} waits', native(tool, args) == 'outside')
for tool, args in READING_ARGS:
    check(f'{tool} {args} runs', native(tool, args) == 'free')

# Through the hub, for a connection the owner added by hand (nothing in the catalogue about it).
sent = []


async def record(route, fn, args):
    sent.append(fn)
    return 'sent'


mcp_client.call_route = record
store = team_approval.ApprovalStore(os.path.join(os.environ['NAOTA_STATE_DIR'], 'units.sqlite3'))


def through_hub(tool, args=None, connector='custom', mode='gated', **extra):
    """(ran, the calls now waiting for the owner)."""
    sent.clear()
    entry = {
        'spec': {'url': 'http://127.0.0.1:1'},
        'tool': tool,
        'conn': {'id': 'c-' + tool, 'connector_id': connector, 'perm': 'full', 'label': 'Mine'},
        **extra,
    }
    gate = team_gate.open_gate(store, 'tm', 'task', 'step')
    token = turn_context.bind(turn_context.make('team', team_gate=gate.gate_id))
    try:
        asyncio.run(mcp_hub._guard(entry, tool, mode)(args or {}))
    finally:
        turn_context.reset(token)
        waiting = team_gate.close_gate(gate.gate_id)['blocked']
    return bool(sent), [item['name'] for item in waiting]


for tool in ('get_customers', 'pos_customer_list', 'report_sales', 'check_stock', 'compare_periods'):
    check(f'hub: {tool} runs', through_hub(tool) == (True, []), through_hub(tool))
for tool in ('trigger_workflow', 'charge_card', 'get_and_erase', 'checkout'):
    check(f'hub: {tool} waits', through_hub(tool) == (False, [tool]), through_hub(tool))
    check(f'hub: {tool} runs at full', through_hub(tool, mode='full') == (True, []))

declared = {'annotations': {'readOnlyHint': True}}
not_read = {'annotations': {'readOnlyHint': False}}
check('hub: declared read-only runs', through_hub('sales_today', **declared) == (True, []))
check('hub: undeclared waits', through_hub('sales_today') == (False, ['sales_today']))
check('hub: declared as not read-only waits', through_hub('get_report', **not_read)[0] is False)
check('hub: a declaration does not cover the name', through_hub('get_and_erase', **declared)[0] is False)
check(
    'hub: the catalogue decides for its own connectors',
    through_hub('get_thread', connector='gmail') == (True, [])
    and through_hub('zalo_list_threads', connector='zalo') == (True, []),
)

print('\n' + (f'{len(failures)} FAILED: {failures}' if failures else 'all passed'))
raise SystemExit(1 if failures else 0)
