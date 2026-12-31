"""A Zalo message its sender took back says so in the inbox and is never a message of its own.

    python tests/run.py zalo_recalled      (offline)

Zalo replays a recall after a reconnect as a `chat.undo` message whose content names the message.
It used to be stored as `[chat.undo: {"globalMsgId":...}]`, as if the customer had written that.
"""

from _paths import SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-recall-')

import conversations
import zalo_personal_channel as zc

_errors = []


def check(name, ok, extra=''):
    print(('OK  ' if ok else 'FAIL') + ' ' + name + (f'  [{extra}]' if extra and not ok else ''))
    if not ok:
        _errors.append(name)


CONN = {'id': 'zalo-1', 'label': 'Shop', 'connector_id': 'zalo'}
NAMES = {'t1': {'name': 'Lan', 'type': 'dm'}, 'g1': {'name': 'Nhóm', 'type': 'group'}}
given = []
zc._giao_cho_bot = lambda conn, ev: given.append(ev['text'])
NOW = time.time()


def raw(number, chat='t1', **fields):
    kind = 'group' if chat == 'g1' else 'dm'
    base = {'id': str(number), 'threadId': chat, 'threadType': kind, 'senderId': 'k1'}
    return {**base, 'senderName': 'Lan', 'timestamp': int(NOW * 1000), 'type': 'text', **fields}


def undo_text(target):
    return f'[chat.undo: {{"globalMsgId":{target},"cliMsgId":77,"deleteMsg":1,"srcId":5,"destId":6}}]'


def rows(chat='t1'):
    cid = conversations.conversation_id_of('zalo_personal', 'zalo-1', chat)
    return cid, conversations.tin_nhan(cid)


def recalled(chat='t1'):
    return [m['text'] for m in rows(chat)[1] if m['metadata'].get('recalled')]


zc._ghi_lo(CONN, [raw(101, text='Giá 5 triệu nhé'), raw(102, text='Còn hàng không'), raw(103, 'g1', text='abc')], NAMES)
new, _dup = zc._ghi_lo(CONN, [raw(104, type='chat.undo', text=undo_text(101))], NAMES)
cid, stored = rows()
check('the message is marked and keeps its words', recalled() == ['Giá 5 triệu nhé'], stored)
check('the recall is not a message', len(stored) == 2 and new == 0, stored)
check('the bot is not handed the recall', not [t for t in given if 'undo' in t], given)
check('the open page is told', list(conversations.recalled_of(cid)) == [stored[0]['id']])

zc._ghi_lo(CONN, [raw(105, type='undo', undo={'targetMsgId': '102', 'targetCliMsgId': '9'})], NAMES)
check('the shape for a live recall', recalled() == ['Giá 5 triệu nhé', 'Còn hàng không'])
zc._ghi_lo(CONN, [raw(106, type='chat.undo', content={'globalMsgId': 103, 'cliMsgId': 0})], NAMES)
check('another chat is never touched', recalled('g1') == [])
zc._ghi_lo(CONN, [raw(107, 'g1', type='chat.undo', content={'globalMsgId': 103, 'cliMsgId': 0})], NAMES)
check('a group, with the raw content of an older MCP', recalled('g1') == ['abc'])
zc._ghi_lo(CONN, [raw(108, type='chat.undo', text=undo_text(999)), raw(109, type='chat.undo')], NAMES)
check('a recall of an unknown message changes nothing', len(rows()[1]) == 2)
zc._ghi_lo(CONN, [raw(110, text='[chat.undo: {"globalMsgId":110}]')], NAMES)
check('a customer typing such text is a message', len(rows()[1]) == 3 and len(recalled()) == 2)

# The two other ways in: the history file and "Import old messages".
history = [
    {**raw(0, text='Tin lỡ'), 'msgId': '201'},
    {**raw(0, type='chat.undo', text=undo_text(201)), 'msgId': '202'},
]
for item in history:
    item.pop('id')
zc._TT['zalo-1'] = {'ten': NAMES, 'first_read': NOW - 60}
zc.catch_up(CONN, history)
check('caught up from the history file', 'Tin lỡ' in recalled() and len(rows()[1]) == 4, rows()[1])

old = [
    {**raw(0, 't2', text='Tin cũ'), 'msgId': '301'},
    {**raw(0, 't2', type='chat.undo', text=undo_text(301)), 'msgId': '302'},
]
for item in old:
    item.pop('id')


async def fake_goi(conn, tool, args):
    return {'messages': old} if tool == 'zalo_search_history' else {}


zc._goi = fake_goi
zc.ket_noi_theo_id = lambda cid: CONN
result = asyncio.run(zc.nhap_lich_su('zalo-1'))
check('imported old messages', result.get('so_tin') == 1 and recalled('t2') == ['Tin cũ'], result)

raise SystemExit(1 if _errors else 0)
