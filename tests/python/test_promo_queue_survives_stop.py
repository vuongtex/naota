"""The queue of waiting advertising messages when the server stops half-way through sending it: the ones
not reached yet are still waiting, and the ones that went out do not go out again.

    python tests/run.py promo_queue_survives_stop
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import datetime
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-promostop-')
sys.stdout.reconfigure(encoding='utf-8')

import conversations  # noqa: E402
import promo_gate  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


base = promo_gate.next_open(datetime.datetime.now().timestamp()) + 3600  # inside the allowed hours
check('(setup) an allowed hour', promo_gate.in_window(base))
chats = [
    conversations.ghi_su_kien(
        {'channel': 'telegram', 'account_id': 'a', 'external_chat_id': f'c{n}', 'chat_type': 'private',
         'sender_type': 'customer', 'sender_id': f'c{n}', 'sender_name': 'K', 'text': 'hi'}
    )['conversation_id']
    for n in range(5)
]  # fmt: skip
for chat in chats:
    promo_gate.enqueue(chat, '[QC] Sale', base - 60)
went = []


async def send_until_power_cut(item):
    if len(went) == 2:
        raise asyncio.CancelledError  # the server stops here
    went.append(item['conversation_id'])
    return True, ''


async def half_way():
    try:
        await promo_gate.flush_due(send_until_power_cut, base)
    except asyncio.CancelledError:
        pass


asyncio.run(half_way())
waiting = [row['conversation_id'] for row in promo_gate.queued()]
check('the messages not reached yet still wait', set(waiting) >= set(chats[3:]), waiting)
check('the ones that went out are not waiting', not set(waiting) & set(went), (waiting, went))


async def send(item):
    went.append(item['conversation_id'])
    return True, ''


asyncio.run(promo_gate.flush_due(send, base + 60))
check('the next round sends the rest, nobody twice', len(went) == len(set(went)) and set(chats[3:]) <= set(went), went)
check('the queue is empty again', promo_gate.queued() == [])


# An owner who erases a customer while the queue is being sent.
for chat in chats:
    promo_gate.enqueue(chat, '[QC] Mới', base + 100)


async def erase_next(item):
    went.append(('second', item['conversation_id']))
    promo_gate.forget_chat(chats[-1])
    return True, ''


asyncio.run(promo_gate.flush_due(erase_next, base + 200))
check('a customer erased meanwhile gets nothing', ('second', chats[-1]) not in went, went)

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_promo_queue_survives_stop: all pass')
