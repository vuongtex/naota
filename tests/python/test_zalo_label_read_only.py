"""Zalo labels reach the inbox tags; nothing ever goes back (the default).

    python tests/run.py zalo_label_read_only      (no network: naota-zalo is faked)

What it pins:
  1. no click, reading or leftover runs a Zalo command, and nothing queues up for the day writing
     is switched on;
  2. a tag the owner put on is never taken off by a reading, one taken off is not put back;
  3. a label changed in the Zalo app still changes the inbox;
  4. "stay out of chats labelled ..." counts the Zalo labels as before, plus the inbox tags, while
     the bot's prompt gets the Zalo labels only;
  5. several accounts, and names that differ in case, share one tag without mixing chats up.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-label-read-')
os.environ['NAOTA_STATE_DIR'] = STATE
os.environ['NAOTA_SESSIONS_DB'] = str(Path(STATE) / 'sessions.db')
os.environ.pop('NAOTA_ZALO_LABEL_WRITE', None)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import chatbot_runtime, conversations, zalo_cli, zalo_label_sync as sync  # noqa: E402
import zalo_personal_channel as zc  # noqa: E402

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(name)


if STATE not in str(conversations.DB_PATH):
    print(f'FAIL inbox store sits outside the temp folder: {conversations.DB_PATH}. STOP.')
    sys.exit(1)

zalo = {'z1': {'Gia đình': ['111', '900'], 'Khách hàng': ['222']}, 'z2': {'GIA ĐÌNH': ['222']}}
commands = []


async def fake_mcp(conn, _tool, _args):
    labels = zalo[conn['id']].items()
    return {
        'labels': [
            {'id': number, 'name': name, 'threads': [{'threadId': c} for c in chats]}
            for number, (name, chats) in enumerate(labels)
        ]
    }


async def fake_cli(_conn, command, *_rest, **_more):
    commands.append(command)
    return False, None, 'must not run'


zc._goi = fake_mcp
zc.ket_noi_theo_id = lambda cid: {'id': cid, 'env': {'HOME': 'H'}} if cid in zalo else None
zalo_cli.run_cli = fake_cli
sync.GATHER_S = 0


def chat(external, account='z1', chat_type='private'):
    conversations.ghi_su_kien(
        {
            'channel': 'zalo_personal',
            'account_id': account,
            'external_chat_id': external,
            'chat_type': chat_type,
            'sender_type': 'customer',
            'sender_id': external,
            'text': 'chào',
            'external_message_id': f'm-{account}-{external}',
        }
    )
    with conversations._session() as db:
        return db.execute(
            'SELECT id FROM conversations WHERE channel_account_id=? AND external_chat_id=?',
            (f'zalo_personal:{account}', external),
        ).fetchone()[0]


def tags(conversation):
    found = conversations.conversation_tags([conversation]).get(conversation, [])
    return sorted(tag['name'] for tag in found)


def read_zalo():
    async def go():
        for account in zalo:
            if account in zc._LABELS:
                zc._LABELS[account]['at'] = 0
            await zc._cached_labels(account)
        await asyncio.sleep(0.05)

    asyncio.run(go())


def click(conversation, name, on):
    tag_id = next(t['id'] for t in conversations.list_tags() if t['name'] == name)
    conversations.set_conversation_tag(conversation, tag_id, on)

    async def go():
        sync.tag_clicked(conversation, tag_id, on)
        await asyncio.sleep(0.05)

    asyncio.run(go())


def states():
    with conversations._session() as db:
        return {row[0] for row in db.execute('SELECT state FROM zalo_label_links')}


def silent(external, skip, account='z1'):
    meta = {
        'chat_id': external,
        'chat_type': 'private',
        'user_id': external,
        'account_id': account,
        '_kenh': 'zalo_personal',
        'platform': 'zalo_personal',
        'zalo_labels': asyncio.run(zc.labels_of_chat(account, external)),
        'inbox_tags': sync.tags_of_chat(account, external),
    }
    bot = {'audience': 'all', 'skip_labels': [skip], 'enabled': True}
    return chatbot_runtime._ly_do_im(bot, meta) == 'tag_bo_qua'


mother, group, buyer, own = chat('111'), chat('900', chat_type='group'), chat('222'), chat('444')
buyer_two, stranger_two = chat('222', 'z2'), chat('111', 'z2')
family, _why = conversations.create_tag('gia đình', 'pink')
conversations.create_tag('VIP')
conversations.set_conversation_tag(own, family['id'])
conversations.set_conversation_tag(group, family['id'])

check('writing is locked by default', sync.WRITE_TO_ZALO is False)
read_zalo()
check('labels come in', tags(mother) == ['gia đình'] and tags(buyer) == ['Khách hàng'])
check('both accounts share one tag whatever the case', len(conversations.list_tags()) == 3)
check('...each for its own chats', tags(buyer_two) == ['gia đình'] and tags(stranger_two) == [])

click(buyer, 'gia đình', True)
click(mother, 'gia đình', False)
for _ in range(3):
    read_zalo()
check('put on here: stays on', tags(buyer) == ['Khách hàng', 'gia đình'], tags(buyer))
check('taken off here: stays off', tags(mother) == [], tags(mother))
check('a tag set before the first reading stays', tags(own) == ['gia đình'])

zalo['z1']['Gia đình'] = ['222', '444']
read_zalo()
zalo['z1']['Gia đình'] = []
read_zalo()
check(
    "come and gone on Zalo: the owner's own tags stay",
    'gia đình' in tags(buyer) and tags(own) == ['gia đình'] and tags(group) == ['gia đình'],
    (tags(buyer), tags(own), tags(group)),
)
zalo['z1']['Gia đình'] = ['111']
read_zalo()
check('taken off, then newly labelled on Zalo: comes in again', tags(mother) == ['gia đình'])
zalo['z1'] = {'Gia đình': ['111'], 'Khách hàng': []}
read_zalo()
check('a label taken off on Zalo leaves the inbox', tags(buyer) == ['gia đình'], tags(buyer))
zalo['z2']['GIA ĐÌNH'] = []
read_zalo()
check('one account losing it does not touch the other', tags(mother) == ['gia đình'])
check('...only its own chat', tags(buyer_two) == [])

# The skip box: Zalo labels as before, plus the inbox tags.
click(mother, 'gia đình', False)
check('a label on Zalo counts even when the tag was taken off here', silent('111', 'Gia đình'))
check('a tag put on here counts', silent('222', 'GIA ĐÌNH'))
click(buyer, 'VIP', True)
check('so does a tag with no label on Zalo', silent('222', 'vip'))
check('other chats are answered', not silent('111', 'VIP') and not silent('222', 'Khách hàng'))
check('the prompt still gets the Zalo labels only', asyncio.run(zc.labels_of_chat('z1', '222')) == [])

# Nothing waits for writing to be switched on.
with conversations._session() as db:
    db.execute("INSERT INTO zalo_label_links VALUES(?, ?, 'add')", (group, conversations.list_tags()[1]['id']))
    db.commit()
read_zalo()
check('no click is waiting, old leftovers included', states() <= {'seen', 'here', 'away'}, states())
asyncio.run(sync.write_once('z1'))
sync.WRITE_TO_ZALO = True
read_zalo()
check('switching writing on later sends nothing', sync._waiting('z1') == [] and commands == [], commands)

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nPASS')
