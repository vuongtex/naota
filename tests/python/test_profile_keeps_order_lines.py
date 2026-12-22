"""The order lines Naota writes in a customer's profile are proof of real orders: a rewrite of the profile
by the background model never drops, edits or invents one, and the profile's days follow the owner's clock.

    python tests/run.py profile_keeps_order_lines      (no network: fake model)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import calendar
import os
import sys
import tempfile
from datetime import timedelta, timezone

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-profileorders-')
sys.stdout.reconfigure(encoding='utf-8')

import conversations  # noqa: E402
import customer_profile as cp  # noqa: E402
import localefmt  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:400]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


def say(who, text):
    return conversations.ghi_su_kien(
        {'channel': 'telegram', 'account_id': 'a', 'bot_id': 'b', 'external_chat_id': 'c1', 'chat_type': 'private',
         'sender_type': who, 'sender_id': 'c1', 'sender_name': 'Lan', 'text': text}
    )['conversation_id']  # fmt: skip


answer = ['']


async def model(prompt):
    return answer[0]


cp.wire(ask=model, get_bot=lambda bot_id: {'id': bot_id})
chat = say('customer', 'Mình là Lan')
say('ai', 'Dạ chào chị Lan')
ONE = 'Đơn đã tạo trên POS: mã DH12, 2 x Áo khoác, tổng 450.000 (10/12/2026)'
TWO = 'Đơn trên POS: mã DH15, 1 x Mũ, tổng 90.000 (11/12/2026)'
conversations.set_note(chat, f'Tên và cách xưng hô: Lan (01/12/2026)\n{ONE}\n{TWO}')


def rewrite(text):
    answer[0] = text
    say('customer', 'mình thích màu xanh')
    say('ai', 'dạ')
    outcome = asyncio.run(cp.update(chat))
    return outcome, str(conversations.profile_read(chat)['note'])


outcome, note = rewrite('Tên và cách xưng hô: Lan (01/12/2026)\nQuan tâm: màu xanh')
check('the profile was updated', outcome == 'updated' and 'màu xanh' in note, (outcome, note))
check('order lines the model left out are still there', ONE in note and TWO in note, note)
outcome, note = rewrite(f'Tên và cách xưng hô: Lan\n{ONE.replace("450.000", "45.000")}\nĐơn đã tạo trên POS: mã DH99, 9 x Vàng, tổng 0 (12/12/2026)')
check('an altered order line is put back as it was', ONE in note and '45.000' not in note.replace('450.000', ''), note)
check('an order the model made up is not kept', 'DH99' not in note, note)
check('no line twice', note.count('DH12') == 1 and note.count('DH15') == 1, note)
long_text = '\n'.join(f'Quan tâm: món số {n} ' + 'rất thích ' * 12 for n in range(60))
outcome, note = rewrite(long_text)
check('a profile at its ceiling still keeps them', ONE in note and TWO in note and len(note) <= cp.MAX_PROFILE_CHARS, len(note))

real_tz = localefmt.tz
localefmt.tz = lambda *a: timezone(timedelta(hours=-10))
moment = calendar.timegm((2026, 12, 15, 0, 30, 0))
check("days follow the owner's clock", cp._day_text(moment) == '14/12/2026', cp._day_text(moment))
localefmt.tz = real_tz

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_profile_keeps_order_lines: all pass')
