"""A connection never does more than its level, whatever a vendor adds to its tools.

    python tests/run.py connector_permission_floor      (offline)

  1. A tool the connector does not declare is a write, never a read.
  2. A name with a word like send, trash or pay is danger unless the connector declares that tool.
  3. The server's own hints only make a class stricter.
  4. The built-in templates class every tool of their vendor's current list as listed below.
  5. A refusal says which screen raises the level.
  6. The hub enforces it end to end, and bookkeeping still knows a harmless read.
"""

from _paths import ROOT, SERVER, ui_label  # noqa: F401
import asyncio, json, os, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-floor-')

import mcp_catalog as mc  # noqa: E402
import mcp_hub  # noqa: E402

failed = []


def check(label, passed, seen=''):
    print(f'ok   {label}' if passed else f'FAIL {label}  {seen!r}')
    if not passed:
        failed.append(label)


def expect(connector, tool, level, why='', args=None):
    got = mc.classify(connector, tool, args)
    check(f'{(connector or {}).get("id", "custom")}: {tool} is {level} {why}'.rstrip(), got == level, got)


def hinted(connector, **hints):
    return mc.with_server_hints(connector, hints)


# --- 1. undeclared ---
for name in ('get_events', 'list_orders', 'trigger_sync', 'brand_new_tool', 'apply_migration', ''):
    expect(None, name, 'write', '(nobody declared it)')
SHOP = {
    'id': 'shop',
    'tool_meta': {
        'read': ['get_*', 'send_status'],
        'write': ['*label*', 'reply_draft'],
        'danger': ['close_shop'],
    },
}
expect(SHOP, 'get_items', 'read')
expect(SHOP, 'items', 'write', '(not on any list)')

# --- 2. the floor by whole word ---
for name in (
    'send_mail', 'sendMail', 'mail-send', 'SEND_MAIL', 'mail.send', 'reply_all', 'forwardThread', 'trash_note',
    'deleteDNSRecordsV1', 'pay_invoice', 'purchase_credits', 'refund_order', 'transfer_funds', 'publish_page',
    'deploy_site', 'execute', 'get_and_delete', 'delete_label', 'sendmail', 'slack_post_message', 'create_post',
    'post_tweet', 'charge_card', 'post_report', 'slack_post_summary', 'view_and_post', 'posts_create',
):  # fmt: skip
    expect(SHOP, name, 'danger')
    expect(None, name, 'danger')
for name in ('get_post', 'wp_list_posts', 'searchTweets', 'get_charge'):
    expect(None, name, 'write', '(only read)')
expect(SHOP, 'send_status', 'read', '(declared by its exact name)')
expect(SHOP, 'reply_draft', 'write', '(declared by its exact name)')
expect(SHOP, 'get_sender', 'read', '(sender is not the word send)')
expect(SHOP, 'payment_label', 'write', '(payment is not the word pay)')

ACTIONS = {'id': 'pos', 'arg_rules': {'param': 'action', 'read_values': ['list']}}
expect(ACTIONS, 'pos_order', 'read', '(action=list)', {'action': 'list'})
expect(ACTIONS, 'pos_order', 'write', '(action=create)', {'action': 'create'})
expect(ACTIONS, 'pos_refund', 'danger', '(the word wins over the action)', {'action': 'list'})

LAST = {'id': 'last', 'tool_meta': {'read': ['find'], 'write': ['add_one'], 'danger': ['*']}}
expect(LAST, 'add_one', 'write', "('*' means anything not named elsewhere)")
expect(LAST, 'anything_else', 'danger')

# --- 3. server hints ---
expect(hinted(None, readOnlyHint=True), 'get_events', 'write', '(a hint never loosens)')
expect(hinted(None, readOnlyHint=True, destructiveHint=False), 'send_mail', 'danger')
expect(hinted(SHOP, readOnlyHint=False), 'get_items', 'write', '(server says it changes things)')
expect(hinted(SHOP, readOnlyHint=False), 'send_status', 'read', '(the exact declaration stands)')
expect(hinted(None, destructiveHint=True), 'tidy_up', 'danger')
expect(hinted(None, destructiveHint=True, readOnlyHint=True), 'tidy_up', 'write')
expect(hinted(SHOP, destructiveHint=True), 'add_label', 'write', '(a checked write pattern stands)')
check('no hints leave the connector as it is', mc.with_server_hints(SHOP, {}) is SHOP)
check('broken hints are ignored', mc.with_server_hints(SHOP, ['x']) is SHOP)

# --- 4. the built-in templates against the vendors' lists, December 2026 ---
VENDOR = {
    'gmail': {  # developers.google.com/workspace/gmail/api/guides/configure-mcp-server
        'read': 'search_threads get_thread get_message get_draft list_labels list_drafts list_filters '
        'download_gmail_attachment',
        'write': 'create_draft update_draft create_label update_label label_message label_thread unlabel_message '
        'unlabel_thread update_message_labels untrash_message untrash_thread unmark_message_spam '
        'unmark_thread_spam',
        'danger': 'send_message reply forward trash_message trash_thread mark_message_spam mark_thread_spam '
        'apply_sensitive_message_label apply_sensitive_thread_label create_filter',
    },
    'google-calendar': {
        'read': 'list_events get_event list_calendars suggest_time search_events',
        'write': 'create_event update_event respond_to_event',
        'danger': 'delete_event',
    },
    'google-ads': {  # google-ads-mcp 0.0.7
        'read': 'customers_list_accessible_customers metadata_get_resource_metadata search_search',
        'write': 'assets_create_asset',
        'danger': 'assets_upload_video_asset labels_manage_labels labels_manage_label_associations '
        'criteria_manage_negative_keywords criteria_manage_shared_negative_sets campaigns_update_budget',
    },
    'google-keep': {  # keep-mcp 2.10.0
        'read': 'find get_note list_labels list_note_collaborators list_note_media',
        'write': 'create_note create_list update_note add_list_item update_list_item delete_list_item '
        'move_list_item reorder_list_items set_note_color pin_note archive_note restore_note create_label '
        'add_label_to_note remove_label_from_note download_media',
        'danger': 'trash_note delete_note delete_label replace_list_items add_note_collaborator '
        'remove_note_collaborator',
    },
    'google-search-console': {  # mcp-server-gsc 0.4.0
        'read': 'batch_url_inspect brand_split compare_periods detect_content_decay detect_quick_wins '
        'detect_traffic_drops diagnose_site find_cannibalization find_ctr_opportunities get_sitemap '
        'index_inspect list_sitemaps list_sites multi_site_overview search_analytics '
        'diagnose_traffic_drop indexing_audit weekly_seo_report',
        'write': 'add_site submit_sitemap',
        'danger': 'delete_site delete_sitemap',
    },
    'notebooklm': {  # notebooklm-py[mcp]
        'read': 'notebook_list notebook_describe source_list source_read source_wait source_search '
        'source_list_play_books await_upload studio_list studio_status research_status share_status chat_status '
        'suggest_prompts server_info',
        'write': 'chat_start chat_ask chat_cancel chat_configure note_save notebook_create notebook_rename '
        'source_add source_add_widget source_add_play_book source_add_drive_file source_rename studio_generate '
        'studio_rename studio_retry studio_download research_start research_import research_cancel',
        'danger': 'notebook_delete source_delete studio_delete share_set_access share_set_user share_remove_user',
    },
    'google-sheets': {  # mcp-google-sheets 0.6.3
        'read': 'get_sheet_data get_sheet_formulas list_sheets get_multiple_sheet_data '
        'get_multiple_spreadsheet_summary list_spreadsheets list_folders search_spreadsheets find_in_spreadsheet',
        'write': 'update_cells batch_update_cells batch_update add_rows add_columns add_chart copy_sheet '
        'rename_sheet create_sheet create_spreadsheet',
        'danger': 'share_spreadsheet',
    },
}
for cid, levels in VENDOR.items():
    entry = mc.get(cid)
    for level, names in levels.items():
        for name in names.split():
            expect(entry, name, level)

# Both of these servers mark nearly every edit as destructive. Drafting must keep working there.
for cid, name in (
    ('google-sheets', 'update_cells'),
    ('google-sheets', 'rename_sheet'),
    ('google-workspace', 'modify_sheet_values'),
    ('google-workspace', 'find_and_replace_doc'),
):
    expect(hinted(mc.get(cid), destructiveHint=True, readOnlyHint=False), name, 'write', '(with hints)')
expect(hinted(mc.get('google-workspace'), readOnlyHint=False), 'get_gmail_attachment_content', 'read')

import botcake_mcp  # noqa: E402

botcake = {tool['name']: mc.classify(mc.get('botcake'), tool['name']) for tool in botcake_mcp.TOOLS}
verbs = {name: verb for name, (verb, _path, _body) in botcake_mcp._ENDPOINTS.items()}
check(
    'botcake: every GET is a read, and nothing else is',
    all((level == 'read') == (verbs[name] == 'GET') for name, level in botcake.items()),
    botcake,
)
check('botcake: sending to a customer is danger', botcake['botcake_send_flow'] == 'danger')

# No built-in template leaves a tool it was not checked for to a guess.
raw = json.loads((ROOT / 'system' / 'mcp-catalog.json').read_text(encoding='utf-8'))
for entry in raw['connectors']:
    for name in ('brand_new_tool_xyz', 'deleteEverything', 'send_thing'):
        check(f'{entry["id"]}: {name} is no read', mc.classify(entry, name) != 'read')

# No text promises that Gmail cannot send.
gmail_text = json.dumps(mc.get('gmail'), ensure_ascii=False).lower()
english = (ROOT / 'system' / 'mcp-catalog.en.json').read_text(encoding='utf-8').lower()
check('the Gmail card no longer says there is no send tool', 'tool gửi thẳng' not in gmail_text)
check('... in English either', 'no direct send tool' not in english)

# --- 5. where to raise the level ---
_ok, why = mc.allowed(mc.get('gmail'), 'safe', 'full', 'send_message', {})
check('refused at Drafts', not _ok, why)
PAGE, EDIT = ui_label('page.mcp.label'), ui_label('cs.cn_menu_perm')
DRAFTS, FULL = ui_label('cs.cn_perm_safe'), ui_label('cs.cn_perm_full')
check('the refusal names the page, the button and the level',
      all(word in why for word in (f'trang {PAGE}', f"'{EDIT}'", f"'{FULL}'")), why)  # fmt: skip
_ok, why = mc.allowed(None, 'readonly', 'full', 'get_events', {})
check('an undeclared tool asks for Drafts, not more', not _ok and f"'{DRAFTS}'" in why and FULL not in why, why)
_ok, why = mc.allowed(mc.get('gmail'), 'full', 'auto', 'send_message', {})
check('a limited job is told to look at the job', not _ok and 'việc nền' in why and EDIT not in why, why)

_ok, why = mc.allowed(None, 'readonly', 'suggest', 'get_events', {})
check('both the connection and the job are named at once', EDIT in why and 'bot đang chạy' in why, why)

# --- 6. through the hub ---
sent = []


async def fake_call_route(route, fn, args):
    sent.append(fn)
    return '{"ok": true}'


mcp_hub.mcp_client.call_route = fake_call_route


def run(tool, perm, connector_id='custom', hints=None):
    sent.clear()
    conn = {'id': 'c1', 'label': 'x', 'perm': perm, 'connector_id': connector_id}
    entry = {'conn': conn, 'tool': tool, 'spec': {}, 'hints': hints or {}}
    answer = asyncio.run(mcp_hub._guard(entry, 'x__' + tool, 'full')({}))
    return bool(sent), answer


for tool, perm, cid, goes in (
    ('send_message', 'safe', 'gmail', False),
    ('trash_thread', 'safe', 'gmail', False),
    ('send_message', 'full', 'gmail', True),
    ('create_draft', 'safe', 'gmail', True),
    ('search_threads', 'readonly', 'gmail', True),
    ('criteria_manage_negative_keywords', 'readonly', 'google-ads', False),
    ('criteria_manage_negative_keywords', 'safe', 'google-ads', False),
    ('get_events', 'readonly', 'custom', False),
    ('get_events', 'safe', 'custom', True),
    ('send_mail', 'safe', 'custom', False),
):
    went, answer = run(tool, perm, cid)
    check(f'hub: {cid} {tool} at {perm} {"runs" if goes else "is refused"}', went == goes, answer)
went, answer = run('tidy_up', 'safe', hints={'destructiveHint': True})
check('hub: a tool its server calls destructive is refused at Drafts', not went, answer)

import mcp_client  # noqa: E402

box = mcp_client._ToolCatalog()
marked = {'name': 'tidy_up', 'annotations': {'destructiveHint': True}}
mcp_client._add_connection_tools(box, {'id': 'c1', 'slug': 'c1'}, {}, [marked, {'name': 'plain'}])
hints = {row['tool']: row['hints'] for row in box.routes.values()}
check('the server hints travel with the tool', hints == {'tidy_up': {'destructiveHint': True}, 'plain': {}}, hints)

specs = [{'fn': 'x__a'}, {'fn': 'x__b'}]
for perm, mode, word in (('readonly', 'full', 'Sửa quyền'), ('full', 'suggest', 'việc nền')):
    conn = {'id': 'c1', 'label': 'x', 'perm': perm, 'connector_id': 'custom', 'namespace': 'x'}
    routes = {'x__a': {'conn': conn, 'tool': 'get_events'}, 'x__b': {'conn': conn, 'tool': 'list_things'}}
    shown, _route, hidden = mcp_hub._mcp_tools_for_mode(specs, routes, mode, False)
    check(f'hub: undeclared tools are hidden from {perm}/{mode}', shown == [], shown)
    check(f'... and the note says what to raise ({word})', word in mcp_hub._hidden_hint(hidden), hidden)

check('bookkeeping: an undeclared get_ is still a read', mc.reads_by_name(None, 'get_events'))
check('... unless the server says it changes things', not mc.reads_by_name(hinted(None, readOnlyHint=False), 'get_events'))
for name in ('charge_and_check', 'tweet_summary', 'trigger_sync', 'get_and_delete', 'list_and_update', 'create_event'):
    check(f'... and {name} is not', not mc.reads_by_name(None, name))
check('... nor is a declared write', not mc.reads_by_name(mc.get('google-keep'), 'download_media'))

if failed:
    raise SystemExit(f'\n{len(failed)} failed')
print('\nAll passed.')
