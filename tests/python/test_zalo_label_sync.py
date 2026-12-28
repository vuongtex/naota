"""A Zalo label and the inbox tag of the same name, with writing to Zalo switched ON (it is locked
by default, see test_zalo_label_read_only.py).

    python tests/run.py zalo_label_sync      (no network: naota-zalo is faked)

What it pins:
  1. Zalo to inbox: labels become tags, put on or taken off there shows here; tags the owner set
     before, or that have no label, are never taken off;
  2. inbox to Zalo: a click changes only that chat in the label set, every other field goes back as
     it came; groups are written as "g" + id; a failed write is kept and retried;
  3. a click counts for "stay out of chats labelled ..." at once, even before Zalo has it;
  4. a reading that overlapped a write, or an empty one, never undoes anything.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, copy, os, sys, tempfile
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-label-sync-')
os.environ['NAOTA_STATE_DIR'] = STATE
os.environ['NAOTA_SESSIONS_DB'] = str(Path(STATE) / 'sessions.db')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import chatbot_store, conversations, zalo_cli, zalo_label_sync as sync  # noqa: E402
import zalo_personal_channel as zc  # noqa: E402

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(name)


if STATE not in str(conversations.DB_PATH):
    print(f'FAIL inbox store sits outside the temp folder: {conversations.DB_PATH}. STOP.')
    sys.exit(1)


def label(number, text, *members):
    return {
        'id': number,
        'text': text,
        'textKey': f'K{number}',
        'conversations': list(members),
        'color': '#123456',
        'offset': number,
        'emoji': 'x',
        'createTime': 7,
    }


zalo = {'set': [], 'version': 1, 'fail': '', 'updates': [], 'reads': []}
zalo['set'] = [label(1, 'Gia đình', '111', 'g900'), label(2, 'Khách hàng', '222', '777')]


async def fake_mcp(_conn, tool, args):
    assert tool == 'zalo_get_labels', tool
    zalo['reads'].append(args)
    return {
        'labels': [
            {
                'id': lab['id'],
                'name': lab['text'],
                'threads': [{'threadId': m.lstrip('g')} for m in lab['conversations']],
            }
            for lab in zalo['set']
        ]
    }


async def fake_cli(conn, command, positionals=None, options=None, timeout=0):
    assert conn['home'] == 'H', conn
    if zalo['fail']:
        return False, None, zalo['fail']
    if command == ['label', 'update']:
        import json

        body = json.loads(positionals[0])
        assert body['version'] == zalo['version'], body
        zalo['updates'].append(copy.deepcopy(body['labelData']))
        zalo['set'], zalo['version'] = body['labelData'], zalo['version'] + 1
    else:
        assert command == ['label', 'list'], command
    return True, {'labelData': copy.deepcopy(zalo['set']), 'version': zalo['version']}, ''


zc._goi = fake_mcp
zc.ket_noi_theo_id = lambda cid: {'id': cid, 'env': {'HOME': 'H'}} if cid == 'z1' else None
zalo_cli.run_cli = fake_cli
sync.GATHER_S = 0
sync.WRITE_TO_ZALO = True


def chat(external, chat_type='private', channel='zalo_personal', account='z1'):
    conversations.ghi_su_kien(
        {
            'channel': channel,
            'account_id': account,
            'external_chat_id': external,
            'chat_type': chat_type,
            'sender_type': 'customer',
            'sender_id': external,
            'text': 'chào',
            'external_message_id': f'm-{channel}-{external}',
        }
    )
    with conversations._session() as db:
        key = f'{channel}:{account}'
        return db.execute(
            'SELECT id FROM conversations WHERE channel_account_id=? AND external_chat_id=?',
            (key, external),
        ).fetchone()[0]


def tags(conversation):
    return sorted(t['name'] for t in conversations.conversation_tags([conversation]).get(conversation, []))


def read_zalo():
    if 'z1' in zc._LABELS:
        zc._LABELS['z1']['at'] = 0

    async def go():
        await zc._cached_labels('z1')
        await settle()

    asyncio.run(go())


async def settle():
    for _ in range(50):
        await asyncio.sleep(0.01)
        if all(task.done() for task in sync._tasks.values()):
            return


def click(conversation, name, on):
    tag_id = next(t['id'] for t in conversations.list_tags() if t['name'] == name)
    conversations.set_conversation_tag(conversation, tag_id, on)

    async def go():
        sync.tag_clicked(conversation, tag_id, on)
        await settle()

    asyncio.run(go())


def members(name):
    return next(lab['conversations'] for lab in zalo['set'] if lab['text'] == name)


def bot_sees(external):
    return asyncio.run(zc.labels_of_chat('z1', external))


mother, group, buyer, other = chat('111'), chat('900', 'group'), chat('222'), chat('333')
telegram = chat('111', channel='telegram')
vip, _why = conversations.create_tag('VIP', 'red')
family, _why = conversations.create_tag('gia đình', 'pink')
conversations.set_conversation_tag(buyer, vip['id'])
conversations.set_conversation_tag(other, family['id'])

# 1. Zalo to inbox
read_zalo()
check('labels show as tags', tags(mother) == ['gia đình'] and tags(group) == ['gia đình'])
check('a tag of the owner stays beside them', tags(buyer) == ['Khách hàng', 'VIP'], tags(buyer))
check('an existing tag of that name is reused, colour kept', len(conversations.list_tags()) == 3)
check('the same id on another channel is not touched', tags(telegram) == [])
check('a tag set here before the first reading stays', tags(other) == ['gia đình'])
check('reading alone writes nothing to Zalo', zalo['updates'] == [])
zalo['set'][0]['conversations'] = ['g900']
zalo['set'][1]['conversations'].append('333')
read_zalo()
check('taken off on Zalo: off here', tags(mother) == [], tags(mother))
check('put on on Zalo: on here', tags(other) == ['Khách hàng', 'gia đình'], tags(other))
late = chat('777')
read_zalo()
check('a chat that arrives later gets its label', tags(late) == ['Khách hàng'])
kept, zalo['set'] = zalo['set'], []
read_zalo()
check('an empty answer takes nothing off', tags(group) == ['gia đình'] and tags(late) != [])
zalo['set'] = kept
read_zalo()

# 2. Inbox to Zalo
before = copy.deepcopy(zalo['set'])
click(mother, 'gia đình', True)
check('a click reaches Zalo', members('Gia đình') == ['g900', '111'], zalo['set'])
expected = copy.deepcopy(before)
expected[0]['conversations'].append('111')
check('...and nothing else in the set changed', zalo['updates'] == [expected], zalo['updates'])
check('the bot sees it at once', bot_sees('111') == ['Gia đình'])
read_zalo()
check('the next reading asks past the old copy', zalo['reads'][-1] == {'refresh': True})
check('...and leaves the tag on', tags(mother) == ['gia đình'])
click(group, 'gia đình', False)
check('taken off here: off on Zalo, groups included', members('Gia đình') == ['111'])
click(late, 'Khách hàng', True)
check('a click Zalo already has writes nothing', len(zalo['updates']) == 2, len(zalo['updates']))
click(mother, 'VIP', True)
click(telegram, 'gia đình', True)
check('a tag without a label, or another channel, stays here', len(zalo['updates']) == 2)

# 3. Zalo cannot be written: the click counts and is tried again
zalo['fail'] = 'offline'
click(buyer, 'gia đình', True)
click(mother, 'gia đình', False)
check('nothing written', members('Gia đình') == ['111'])
stay_out = {'skip_labels': ['Gia đình']}
check(
    'the bot stays out of a chat just tagged',
    chatbot_store.skips_by_label(stay_out, bot_sees('222')) == 'Gia đình',
)
check(
    'and answers again in a chat just untagged',
    chatbot_store.skips_by_label(stay_out, bot_sees('111')) == '',
)
read_zalo()
check('a reading meanwhile undoes neither', 'gia đình' in tags(buyer) and tags(mother) == ['VIP'])
zalo['fail'] = ''
sync._rest_until.clear()
read_zalo()
check('the write is retried after a later reading', members('Gia đình') == ['222'], zalo['set'])
read_zalo()
check('both sides agree', tags(buyer) == ['Khách hàng', 'VIP', 'gia đình'] and tags(mother) == ['VIP'])

# 4. Overlap, renames, deletes, size
real_goi = zc._goi


async def slow_mcp(conn, tool, args):
    old = await real_goi(conn, tool, args)
    sync._writes['z1'] = sync.writes('z1') + 1  # a write went out while this reading was on its way
    old['labels'] = [{'id': 1, 'name': 'Gia đình', 'threads': []}]
    return old


zc._goi = slow_mcp
read_zalo()
check('a reading older than a write is dropped', 'gia đình' in tags(buyer), tags(buyer))
zc._goi = real_goi
zalo['set'][0]['text'] = 'Người nhà'
read_zalo()
check('renamed on Zalo: the chat moves to that name', 'Người nhà' in tags(buyer), tags(buyer))
check('...and tags the owner set by hand stay', 'gia đình' in tags(other), tags(other))
gone = next(t['id'] for t in conversations.list_tags() if t['name'] == 'Người nhà')
conversations.delete_tag(gone)
read_zalo()
read_zalo()
check(
    'a tag deleted here is not brought back',
    'Người nhà' not in [t['name'] for t in conversations.list_tags()],
)
check('...and its label stays on Zalo', members('Người nhà') == ['222'])
sync.MAX_ARGUMENT = 50
count = len(zalo['updates'])
click(late, 'Khách hàng', False)
check('a set too long for one command is not written', len(zalo['updates']) == count)
check('...the click still counts here', tags(late) == [] and bot_sees('777') == [])
conversations.delete_conversation(late)
with conversations._session() as db:
    left = db.execute('SELECT 1 FROM zalo_label_links WHERE conversation_id=?', (late,)).fetchone()
check('a deleted chat leaves no link behind', left is None)

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nPASS')
