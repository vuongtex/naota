"""Limits on advertising messages Naota sends by itself (Decree 91/2020: 7:00-22:00, 3 a day, "[QC]").

    python tests/run.py promo_gate

Offline, on a temp state folder. Covers the gate's decisions, the waiting queue and the `inbox_reply` tool path.
"""

from _paths import ROOT, SERVER, SYSTEM  # noqa: E402,F401
import asyncio
import importlib.util
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-promo-')

import conversations  # noqa: E402
import promo_gate  # noqa: E402
from routes import conversations as inbox_routes  # noqa: E402

failed = []


def check(label, passed, extra=''):
    print(('ok  ' if passed else 'FAIL ') + label + (f'  [{extra}]' if extra and not passed else ''))
    if not passed:
        failed.append(label)


ZONE = promo_gate._zone()
DAY = datetime(2027, 3, 10, tzinfo=ZONE)


def at(hour, minute=0, days=0):
    return (DAY + timedelta(days=days, hours=hour, minutes=minute)).timestamp()


OWNER_TURN = {'kenh': 'dashboard', 'la_chu': True, 'job': ''}
quiet_chat = {'id': 1, 'last_sender_type': 'ai', 'last_message_at': at(8)}

# 1. Hours and the next opening.
check('10:00 is inside the hours', promo_gate.in_window(at(10)))
check('21:59 is inside', promo_gate.in_window(at(21, 59)))
check('22:00 is outside', not promo_gate.in_window(at(22)))
check('6:59 is outside', not promo_gate.in_window(at(6, 59)))
check('at 23:00 the next opening is 7:00 tomorrow', promo_gate.next_open(at(23)) == at(7, days=1))
check('at 5:00 the next opening is 7:00 today', promo_gate.next_open(at(5)) == at(7))

# 2. What counts as advertising.
reply_chat = {'id': 2, 'last_sender_type': 'customer', 'last_message_at': at(22, 30)}
answer = promo_gate.decide(reply_chat, 'Dạ còn hàng ạ', None, None, now=at(23))
check('a reply to a customer who just wrote is never held', answer['action'] == 'send' and answer['text'] == 'Dạ còn hàng ạ')
owner = promo_gate.decide(quiet_chat, 'Đơn của chị đã gửi', None, OWNER_TURN, now=at(23))
check('one message the owner asked for in chat is not advertising', owner['action'] == 'send' and not owner['promotional'])
loop = promo_gate.decide(quiet_chat, 'Sale 50% hôm nay', None, None, now=at(10))
check('background work is advertising by default, with [QC]', loop['promotional'] and loop['text'] == '[QC] Sale 50% hôm nay')
job = promo_gate.decide(quiet_chat, 'Sale', None, {'kenh': 'dashboard', 'job': 'kanban:5'}, now=at(10))
check('a Kanban job counts as background', job['promotional'])
service = promo_gate.decide(quiet_chat, 'Đơn đã giao', False, None, now=at(23))
check('marked as a service note: sent at once, no prefix', service['action'] == 'send' and service['text'] == 'Đơn đã giao')
marked = promo_gate.decide(quiet_chat, 'Khuyến mãi', True, OWNER_TURN, now=at(10))
check('marked as advertising by the owner: prefixed', marked['promotional'] and marked['text'].startswith('[QC] '))
check('an existing [QC] is not doubled', promo_gate.with_prefix('[QC] abc') == '[QC] abc')

# 3. Outside the hours: deferred to 7:00, never dropped.
night = promo_gate.decide(quiet_chat, 'Sale', None, None, now=at(22, 30))
check('at 22:30 an ad waits for 7:00 tomorrow', night['action'] == 'defer' and night['due'] == at(7, days=1) and night['reason'] == 'hours')

# 4. Three a day per person.
for n in range(3):
    promo_gate.note_sent(7, f'ad {n}', True, now=at(9 + n))
check('three ads counted today', promo_gate.sent_today(7, now=at(13)) == 3)
capped = promo_gate.decide({'id': 7, 'last_sender_type': 'ai'}, 'ad 4', None, None, now=at(13))
check('the fourth ad of the day waits for tomorrow 7:00', capped['action'] == 'defer' and capped['reason'] == 'daily_cap' and capped['due'] == at(7, days=1))
check('the count starts again the next day', promo_gate.sent_today(7, now=at(9, days=1)) == 0)
promo_gate.note_sent(8, 'service', False, now=at(9))
check('a service message does not count against the cap', promo_gate.sent_today(8, now=at(10)) == 0)

# 5. Bulk: the same text to several chats from the owner's chat becomes advertising.
for conv_id in (21, 22):
    verdict = promo_gate.decide({'id': conv_id, 'last_sender_type': 'ai'}, 'Ưu đãi tháng 3', None, OWNER_TURN, now=at(10))
    check(f'bulk: message {conv_id - 20} alone is not yet advertising', not verdict['promotional'])
    promo_gate.note_sent(conv_id, 'Ưu đãi tháng 3', False, now=at(10))
third = promo_gate.decide({'id': 23, 'last_sender_type': 'ai'}, 'ưu đãi   tháng 3', None, OWNER_TURN, now=at(10, 5))
check('bulk: the third chat with the same text is advertising', third['promotional'])

# 6. The waiting queue goes out at 7:00 by itself.
item = promo_gate.enqueue(31, '[QC] Sale', at(7, days=1))
sent = []


async def fake_send(row):
    sent.append(row['text'])
    return True, ''


early = asyncio.run(promo_gate.flush_due(fake_send, now=at(6, days=1)))
check('before 7:00 nothing goes', not sent and early['sent'] == 0)
conversations_chi_tiet = conversations.chi_tiet
conversations.chi_tiet = lambda conv_id: {'id': conv_id}
try:
    morning = asyncio.run(promo_gate.flush_due(fake_send, now=at(7, 1, days=1)))
finally:
    conversations.chi_tiet = conversations_chi_tiet
check('at 7:00 the waiting ad is sent', sent == ['[QC] Sale'] and morning['sent'] == 1)
check('the queue is empty afterwards', promo_gate.queued(31) == [])
check('the sent ad counts for that day', promo_gate.sent_today(31, now=at(8, days=1)) == 1)

# 7. The inbox_reply tool goes through the gate.
spec = importlib.util.spec_from_file_location('inbox_reply_plugin', SYSTEM / 'plugins' / 'inbox-reply' / 'plugin.py')
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
first = conversations.ghi_su_kien(
    {
        'channel': 'telegram',
        'account_id': 'acc1',
        'external_chat_id': 'c-1',
        'sender_type': 'customer',
        'sender_id': 'u1',
        'text': 'hỏi giá',
        'created_at': at(8, days=-5),
    }
)
conv_id = first['conversation_id']
delivered = []


async def fake_owner_reply(cid, text, via='', take_over=True, **_):
    delivered.append(text)
    return {'ok': True, 'message_id': 1, 'conversation': conversations.chi_tiet(cid)}


real_reply, real_time = inbox_routes.owner_reply, promo_gate.time
inbox_routes.owner_reply = fake_owner_reply
ctx = types.SimpleNamespace(vault_root='')
try:
    promo_gate.time = types.SimpleNamespace(time=lambda: at(23, days=1))
    out = asyncio.run(plugin._deliver({'conversation_id': conv_id, 'text': 'Sale cuối tuần'}, ctx))
    check('at night the tool defers a background ad and says so', '"deferred": true' in out and not delivered, out)
    check('the deferred ad waits in the queue with [QC]', [row['text'] for row in promo_gate.queued(conv_id)] == ['[QC] Sale cuối tuần'])
    promo_gate.time = types.SimpleNamespace(time=lambda: at(10, days=1))
    out = asyncio.run(plugin._deliver({'conversation_id': conv_id, 'text': 'Sale trưa nay'}, ctx))
    check('in the day the tool sends the ad with [QC]', delivered == ['[QC] Sale trưa nay'], out)
    out = asyncio.run(
        plugin._deliver({'conversation_id': conv_id, 'text': 'Đơn đã giao', 'promotional': False}, ctx)
    )
    check('a service note from the tool goes as written', delivered[-1] == 'Đơn đã giao', out)
finally:
    inbox_routes.owner_reply, promo_gate.time = real_reply, real_time
check('the tool schema offers the promotional mark', 'promotional' in plugin._reply_spec()['schema']['properties'])

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_promo_gate: all pass')
