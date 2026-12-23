"""A draft order never carries a phone number the customer did not write, its days follow the owner's clock,
and an order whose push was cut off by a server stop warns before it is sent to the POS again.

    python tests/run.py draft_order_phone_and_cut_push      (no network: fake model and POS)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import calendar
import json
import os
import sys
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-orderphone-')
sys.stdout.reconfigure(encoding='utf-8')

import conversations  # noqa: E402
import localefmt  # noqa: E402
import order_draft  # noqa: E402
import order_push  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


def phone_of(value, said):
    msgs = [{'id': 1, 'sender_type': 'customer', 'text': f'lấy 1 áo đỏ, sđt {said} nhé'}]
    answer = {
        'has_order': True,
        'phone': {'value': value, 'quote': f'sđt {said}'},
        'items': [{'name': 'áo đỏ', 'qty': 1, 'quote': 'lấy 1 áo đỏ'}],
    }
    draft = order_draft.parse_answer(json.dumps(answer, ensure_ascii=False), msgs)
    return ((draft or {}).get('fields') or {}).get('phone', {}).get('value')


check('the number as written', phone_of('0912345678', '0912345678') == '0912345678')
check('written with spaces and dots', phone_of('0912345678', '0912 345.678') == '0912345678')
check('+84 written, 0 given', phone_of('0912345678', '+84 912 345 678') == '0912345678')
check('0 written, +84 given', phone_of('+84912345678', '0912345678') == '+84912345678')
check('written without the leading 0', phone_of('0912345678', '912345678') == '0912345678')
check('a wrong first digits is refused', phone_of('0812345678', '0912345678') is None, phone_of('0812345678', '0912345678'))
check('a landline keeps working', phone_of('02838123456', '028 3812 3456') == '02838123456')

# 00:30 UTC on 15 December is still the 14th for an owner ten hours behind (no server here runs there).
moment = calendar.timegm((2026, 12, 15, 0, 30, 0))
real_tz = localefmt.tz
from datetime import timedelta, timezone  # noqa: E402

localefmt.tz = lambda *a: timezone(timedelta(hours=-10))
prompt = order_draft.build_prompt(['x'], 'Lan', moment)
line = order_draft.message_lines([{'sender_type': 'customer', 'text': 'mai giao nhé', 'created_at': moment}])[0]
check("today is the owner's day, not the server's", '14/12/2026' in prompt, prompt[:300])
check('so is the time of each message', line.startswith('[14/12 14:30]'), line)
localefmt.tz = real_tz

chat = conversations.ghi_su_kien(
    {'channel': 'telegram', 'account_id': 'a', 'external_chat_id': 'c1', 'chat_type': 'private', 'sender_type': 'customer',
     'sender_id': 'c1', 'sender_name': 'Lan', 'text': 'chốt 1 áo'}
)['conversation_id']  # fmt: skip
conversations.set_order_draft(
    chat, {'status': 'approved', 'fields': {'name': {'value': 'Lan'}}, 'items': [{'name': 'Áo', 'qty': 1}]}
)
spec = {
    'fn': 'pos__create_order',
    'name': 'create_order',
    'schema': {
        'type': 'object',
        'properties': {'customer_name': {'type': 'string'}, 'items': {'type': 'array', 'items': {'type': 'string'}}},
        'required': ['items'],
    },
}
asked = []


async def power_cut(fn, args):
    asked.append(args)
    raise asyncio.CancelledError


async def cut_push():
    try:
        await order_push.push(chat, [spec], power_cut)
    except asyncio.CancelledError:
        pass


asyncio.run(cut_push())
draft = conversations.chi_tiet(chat)['metadata']['order_draft']
check('(setup) the order had left for the POS', len(asked) == 1)
check('the panel warns that the POS may already have it', (draft.get('pos_try') or {}).get('result') == 'unsure', draft)


async def pos_ok(fn, args):
    return json.dumps({'success': True, 'order': {'id': 'DH1', 'total': 100000}})


done = asyncio.run(order_push.push(chat, [spec], pos_ok))
draft = conversations.chi_tiet(chat)['metadata']['order_draft']
check('a push that works leaves no warning', done.get('ok') and 'pos_try' not in draft and draft['pos']['order_id'] == 'DH1', (done, draft))

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_draft_order_phone_and_cut_push: all pass')
