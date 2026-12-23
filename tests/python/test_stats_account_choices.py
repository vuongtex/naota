"""Which channel accounts the Stats tab offers to pick.

    python tests/python/test_stats_account_choices.py

An account that is no longer connected AND has no chat left is not offered. Everything else is: a
connected one without a chat yet, a disconnected one whose chats remain (old numbers stay
readable), and any account whose connection cannot be checked. No row is ever deleted. Offline;
the real account stores in a temp folder.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
import time
from pathlib import Path

STATE_DIR = tempfile.mkdtemp(prefix='naota-stats-accounts-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR
os.environ['NAOTA_SESSIONS_DB'] = str(Path(STATE_DIR) / 'sessions.db')
os.environ['BRAINS_DIR'] = str(Path(STATE_DIR) / 'brains')

import channel_accounts  # noqa: E402
import conversations  # noqa: E402
import mcp_store  # noqa: E402
import zalo_personal_channel  # noqa: E402
from routes import conversations as inbox_routes  # noqa: E402

failures = []


def check(name, cond, more=''):
    shown = f'  [{more}]' if more and not cond else ''
    print(('ok   ' if cond else 'FAIL ') + name + shown)
    if not cond:
        failures.append(name)


for store_path in (conversations.DB_PATH, channel_accounts.STORE_PATH, mcp_store.STORE):
    if STATE_DIR not in str(store_path):
        print(f'FAIL a store is not in the temp dir: {store_path}. STOP.')
        sys.exit(1)


def customer_writes(channel, account_id, name):
    """One customer message on that account; returns the chat id."""
    stored = conversations.ghi_su_kien(
        {
            'channel': channel,
            'account_id': account_id,
            'account_name': name,
            'external_chat_id': 'chat-1',
            'chat_type': 'private',
            'sender_type': 'customer',
            'sender_id': 'customer-1',
            'sender_name': 'Khách',
            'text': 'Còn hàng không shop',
            'external_message_id': 'm1',
            'created_at': time.time() - 60,
        }
    )
    assert stored.get('ok'), stored
    return stored['conversation_id']


def token_account(channel, name):
    created, problem = channel_accounts.create_account(
        {'channel': channel, 'token': f'token-{name}', 'external_id': name, 'label': name}
    )
    assert created, problem
    return created


def zalo_account(name):
    created, problem = mcp_store.add_connection(
        zalo_personal_channel.CONNECTOR_ID, {'label': name}
    )
    assert created, problem
    return created


def offered():
    return {entry['id'] for entry in conversations.stats_accounts()}


def rows_kept():
    with conversations._session() as db:
        return db.execute('SELECT COUNT(*) FROM channel_accounts').fetchone()[0]


ways = {
    'telegram': (token_account, channel_accounts.delete_account),
    'messenger': (token_account, channel_accounts.delete_account),
    'zalo': (token_account, channel_accounts.delete_account),
    'zalo_oa': (token_account, channel_accounts.delete_account),
    'zalo_personal': (zalo_account, mcp_store.delete_connection),
}
for channel, (connect, disconnect) in ways.items():
    is_token = connect is token_account
    ids = {}
    for role in ('idle', 'gone', 'gone_with_chat'):
        name = f'{channel}-{role}'
        ids[role] = connect(channel, name) if is_token else connect(name)
        chat = customer_writes(channel, ids[role], name)
        if role != 'gone_with_chat':
            conversations.delete_conversation(chat)
    keys = {role: f'{channel}:{raw}' for role, raw in ids.items()}
    check(f'{channel}: connected without a chat is offered', set(keys.values()) <= offered())
    before = rows_kept()
    disconnect(ids['gone'])
    disconnect(ids['gone_with_chat'])
    now = offered()
    check(f'{channel}: still connected, still offered', keys['idle'] in now, now)
    check(f'{channel}: disconnected and no chat left: not offered', keys['gone'] not in now, now)
    check(f'{channel}: disconnected with a chat: offered', keys['gone_with_chat'] in now, now)
    check(f'{channel}: no row was deleted', rows_kept() == before)

# The Stats tab remembered an account that is no longer offered: it falls back to every account.
gone_key = next(
    f'{row["channel"]}:{row["external_account_id"]}'
    for row in conversations.tai_khoan()
    if f'{row["channel"]}:{row["external_account_id"]}' not in offered()
)
end = time.time()
answer = inbox_routes._insights(end - 86400, end, 1, gone_key)
check('a remembered account that is gone becomes "every account"', answer['account'] == '')
check('and the numbers are those of every account', answer['now']['customer'] == len(ways), answer)

# A personal Zalo that is only switched off is still the owner's account.
resting = zalo_account('zalo-resting')
conversations.delete_conversation(customer_writes('zalo_personal', resting, 'zalo-resting'))
mcp_store.toggle_connection(resting)
check('switched off is not disconnected', f'zalo_personal:{resting}' in offered())

# The channel is not loaded (its Store pack is off): nothing can be told, so it stays.
with conversations._session() as db:
    db.execute(
        'INSERT INTO channel_accounts(id, channel, external_account_id, display_name, created_at, updated_at)'
        " VALUES('shop_pack:p1', 'shop_pack', 'p1', 'Pack account', 1, 1)"
    )
    db.commit()
check('a channel that is not loaded keeps its accounts', 'shop_pack:p1' in offered())

# A store that cannot be read never empties the picker, and reading it here never touches it.
for store_path, prefix in (
    (channel_accounts.STORE_PATH, 'telegram:'),
    (mcp_store.STORE, 'zalo_personal:'),
):
    path = Path(store_path)
    good = path.read_bytes()
    everyone = {
        f'{row["channel"]}:{row["external_account_id"]}'
        for row in conversations.tai_khoan()
        if f'{row["channel"]}:'.startswith(prefix)
    }
    path.write_bytes(good[: len(good) // 2])
    check(f'{path.name} damaged: every account stays', everyone <= offered(), offered())
    check(f'{path.name} damaged: left as it was', path.read_bytes() == good[: len(good) // 2])
    path.unlink()
    check(f'{path.name} missing: every account stays', everyone <= offered(), offered())
    path.write_bytes(good)

# The last account of a kind removed: an empty list that reads well is a sure answer.
for entry in channel_accounts.list_accounts():
    channel_accounts.delete_account(entry['id'])
check(
    'every token account disconnected: only those with a chat are left',
    {key for key in offered() if key.startswith('telegram:')}
    == {
        f'telegram:{row["external_account_id"]}'
        for row in conversations.tai_khoan()
        if row['channel'] == 'telegram' and row['so_hoi_thoai']
    },
    offered(),
)

print()
if failures:
    raise SystemExit(f'FAIL {len(failures)}: ' + '; '.join(failures[:5]))
print('ALL OK')
