"""A staff GROUP with one question open: people talking to each other is never sent to the customer. The
answer has to reply to the question, name its code, or tag the bot. A one-to-one staff chat keeps working
with a plain next message.

    python tests/run.py staff_group_answers      (no network: transport and engine are fakes)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import re
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-staffgroup-')
sys.stdout.reconfigure(encoding='utf-8')

import channel_accounts  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import staff_requests as sr  # noqa: E402
import turn_context  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


TG, err = channel_accounts.create_account(
    {'channel': 'telegram', 'token': '123:fake', 'label': 'Shop', 'external_id': 'shop_test_bot'}
)
VAULT = tempfile.mkdtemp(prefix='naota-staffgroup-brain-')
sent, passed_on = [], []


async def fake_send(channel, account, chat_id, text, chat_type='private', **extra):
    sent.append({'chat': str(chat_id), 'text': text})
    return True, ''


def staff_words(system):
    """The staff answer as the prompt of this turn hands it to the AI."""
    found = re.search(r'<shop_data kind="staff_answer">\n(.*?)\n</shop_data>', system, re.S)
    return found and found[1]


async def fake_answer(text, meta, progress, channel='telegram', bot=None, **kw):
    passed_on.append((meta['chat_id'], staff_words(bot['_request']['system'])))
    return {'text': 'Dạ em kiểm tra rồi ạ', 'files': []}


chatbot_runtime.channels.gui = fake_send
chatbot_runtime.wire(
    answer=fake_answer,
    brain_root=lambda brain: VAULT,
    read_agent=lambda brain, slug: ({'name': 'Lan', 'role': 'Bán hàng'}, 'Trả lời ngắn.'),
)


def new_bot(chat_id, chat_type):
    made, problem = chatbot_store.create_bot(
        {
            'name': f'Shop {chat_type}', 'agent_slug': 'sales', 'brain': VAULT, 'account_ids': TG,
            'muc_quyen': 'full', 'xac_nhan_rui_ro': True, 'reply_when': 'mention',
            'staff_contact': json.dumps({'account_id': TG, 'chat_id': chat_id, 'chat_type': chat_type}),
        }
    )  # fmt: skip
    check(f'a bot asking a {chat_type} chat', bool(made), problem)
    return made


async def customer_asks(bot_id, customer, question):
    turn = turn_context.make('telegram', sender_id=customer, chat_type='private', chat_id=customer)
    turn.update(bot_id=bot_id, account_id=TG, chat_message_id='m', user_name='Khách')
    token = turn_context.bind(turn)
    try:
        return await sr.turn_tool('full')[1]['call']({'question': question})
    finally:
        turn_context.reset(token)


async def staff_says(bot_id, chat, chat_type, text, **more):
    meta = {'chat_id': chat, 'chat_type': chat_type, 'account_id': TG, 'user_id': 's', 'user_name': 'Hoa', **more}
    taken = chatbot_runtime._make_precheck_fn(bot_id)(text, meta)
    await asyncio.sleep(0)
    if sr._TASKS:
        await asyncio.gather(*list(sr._TASKS))
    return taken


def say(text, **more):
    return asyncio.run(staff_says(BOT, GROUP, 'group', text, **more))


GROUP = '-100500'
BOT = new_bot(GROUP, 'group')
asyncio.run(customer_asks(BOT, '7001', 'Áo đỏ size M còn không?'))
req = sr.open_for_staff(BOT, TG, GROUP)[0]
question = sent[-1]['text']
check('the question tells the group how to answer', 'Trả lời vào đúng tin này' in question and f"mã #{req['code']}" in question, question)

for chatter in ('chiều nay ai trực', 'ok em', 'mai nghỉ nhé, con ốm'):
    say(chatter)
check('chatter of the group never reaches the customer', passed_on == [], passed_on)
say('còn 3 cái nha', reply_to_text='chiều nay ai trực')
check('a reply to a colleague is chatter too', passed_on == [], passed_on)
check('the question is still open after all that', sr.get(req['id'])['status'] == 'open')

say('còn 5 cái', reply_to_text=question, reply_to_bot=True)
check('a reply to the question is passed on', passed_on == [('7001', 'còn 5 cái')], passed_on)

asyncio.run(customer_asks(BOT, '7002', 'Giao thứ bảy được không?'))
second = sr.open_for_staff(BOT, TG, GROUP)[0]
say('à nhầm, còn 2 cái thôi', reply_to_text=question, reply_to_bot=True)
check('a reply to an ANSWERED question never goes to the next customer', len(passed_on) == 1, passed_on)
say(f"#{second['code']} được, trước 5 giờ")
check('a message with the code is passed on', passed_on[-1] == ('7002', 'được, trước 5 giờ'), passed_on)

asyncio.run(customer_asks(BOT, '7003', 'Giá sỉ?'))
say('giá sỉ 120k', mentioned=True)
check('a message that tags the bot is passed on', passed_on[-1] == ('7003', 'giá sỉ 120k'), passed_on)

asyncio.run(customer_asks(BOT, '7004', 'Câu một?'))
asyncio.run(customer_asks(BOT, '7005', 'Câu hai?'))
before = len(sent)
say('mai họp 8 giờ')
check('two open: chatter gets no "which question" note either', len(sent) == before, sent[before:])
say('được nhé', mentioned=True)
check('two open and the bot tagged: it asks which one', len(sent) == before + 1 and len(passed_on) == 3, sent[before:])

for bot in (BOT,):
    chatbot_store.delete_bot(bot)
PRIVATE = '900000001'
solo = new_bot(PRIVATE, 'private')
asyncio.run(customer_asks(solo, '7009', 'Còn hàng không?'))
check('the one-to-one question keeps its wording', 'Trả lời tin này' in sent[-1]['text'], sent[-1])
asyncio.run(staff_says(solo, PRIVATE, 'private', 'còn nhé'))
check('one-to-one: a plain next message still answers', passed_on[-1] == ('7009', 'còn nhé'), passed_on)

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_staff_group_answers: all pass')
