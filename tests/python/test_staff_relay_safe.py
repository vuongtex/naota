"""Passing a staff answer on to the customer: it says once that an AI is writing, a price the bot made up
waits for the owner, and an answer cut off by a restart is neither forgotten nor sent twice.

    python tests/run.py staff_relay_safe      (no network: transport and engine are fakes)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-staffrelay-')
os.environ.pop('NAOTA_TEST_NO_AI_DISCLOSURE', None)
sys.stdout.reconfigure(encoding='utf-8')

import channel_accounts  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402
import staff_requests as sr  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


TG, _err = channel_accounts.create_account(
    {'channel': 'telegram', 'token': '123:fake', 'label': 'Shop', 'external_id': 'shop_test_bot'}
)
VAULT = tempfile.mkdtemp(prefix='naota-staffrelay-brain-')
sent, bells = [], []
reply = ['Dạ còn 5 cái ạ']
crash = ['']


async def fake_send(channel, account, chat_id, text, chat_type='private', **extra):
    if crash[0] == 'before':
        raise asyncio.CancelledError  # the server stops while the message leaves
    sent.append((str(chat_id), text))
    return True, ''


async def fake_answer(text, meta, progress, channel='telegram', bot=None, **kw):
    if crash[0] == 'engine':
        raise asyncio.CancelledError  # the server stops while the bot writes
    return {'text': reply[0], 'files': []}


chatbot_runtime.channels.gui = fake_send
chatbot_runtime._deps.update(answer=fake_answer, notify=lambda text, channel='': bells.append(text), brain_root=lambda b: VAULT)
bot_id, err = chatbot_store.create_bot(
    {
        'name': 'Shop', 'agent_slug': 'sales', 'brain': VAULT, 'account_ids': TG, 'muc_quyen': 'full',
        'xac_nhan_rui_ro': True, 'price_check': True,
        'staff_contact': json.dumps({'account_id': TG, 'chat_id': '9001', 'chat_type': 'private'}),
    }
)  # fmt: skip
check('a bot for the test', bool(bot_id), err)


def answered(customer, answer, question='Còn hàng không?'):
    conversations.ghi_su_kien(
        {'channel': 'telegram', 'account_id': TG, 'bot_id': bot_id, 'external_chat_id': customer, 'chat_type': 'private',
         'sender_type': 'customer', 'sender_id': customer, 'sender_name': 'Khách', 'text': question}
    )  # fmt: skip
    req = sr.create(
        bot_id=bot_id, channel='telegram', account_id=TG, customer_chat_id=customer, customer_chat_type='private',
        customer_user_id=customer, customer_name='Khách', customer_message_id='', staff_chat_id='9001',
        staff_chat_type='private', question=question,
    )  # fmt: skip
    sr.claim(req['id'], answer, 'Hoa')
    return sr.get(req['id'])


def relay(req):
    async def go():
        try:
            return await chatbot_runtime.relay_staff_answer(req)
        except asyncio.CancelledError:
            return 'stopped'

    return asyncio.run(go())


async def restart():
    sr._RELAYING.clear()
    sr.resume_unfinished(bot_id)
    await asyncio.sleep(0)
    if sr._TASKS:
        await asyncio.gather(*list(sr._TASKS))


relay(answered('701', 'còn 5 cái'))
check('the first words a customer gets from the bot say it is an AI', 'AI' in sent[-1][1] and 'còn 5 cái' in sent[-1][1], sent[-1])
relay(answered('701', 'còn 5 cái'))
check('it is not repeated on the next one', sent[-1][1] == 'Dạ còn 5 cái ạ', sent[-1])

n = len(sent)
reply[0] = 'Dạ giá 990.000đ ạ'
out = relay(answered('702', 'giá 450k', 'Giá bao nhiêu?'))
draft = conversations.draft_of(conversations.chi_tiet(conversations.conversation_id_of('telegram', TG, '702')))
check('a price the staff never gave is not sent', len(sent) == n and out.get('draft'), out)
check('... it waits as a draft and the owner is told', draft and '990.000' in draft['text'] and bells and '990.000' in bells[-1], bells)
reply[0] = 'Dạ giá 450.000đ ạ'
relay(answered('703', 'giá 450k', 'Giá bao nhiêu?'))
check('the price the staff gave goes out', sent[-1][0] == '703' and '450.000' in sent[-1][1], sent[-1])

n = len(sent)
reply[0] = 'Dạ có ạ'
crash[0] = 'engine'
cut = answered('704', 'còn 2 cái')
relay(cut)
crash[0] = ''
check('(setup) the server stopped before the customer got anything', len(sent) == n, sent[n:])
asyncio.run(restart())
check('after the restart the answer still reaches the customer', len(sent) == n + 1 and sent[-1][0] == '704', sent[n:])
asyncio.run(restart())
check('... once', len(sent) == n + 1, sent[n:])

n, rang = len(sent), len(bells)
crash[0] = 'before'
relay(answered('705', 'mai có hàng'))
crash[0] = ''
asyncio.run(restart())
check('stopped while sending: not sent a second time', len(sent) == n, sent[n:])
check('... the owner hears of it, with the staff answer', len(bells) == rang + 1 and 'mai có hàng' in bells[-1], bells[rang:])
asyncio.run(restart())
check('... once', len(bells) == rang + 1, bells[rang:])

with sr._conn() as con:
    con.execute("UPDATE staff_requests SET relay=''")
asyncio.run(restart())
check('answers from before this version are left alone', len(sent) == n and len(bells) == rang + 1)

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_staff_relay_safe: all pass')
