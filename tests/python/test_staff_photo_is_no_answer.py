"""A staff member sends a photo or a file without words while a question is open: that is not an answer, and
the line Naota writes for the file (it names a folder of the server) never goes to the customer. A photo WITH a
caption answers with the caption.

    python tests/run.py staff_photo_is_no_answer      (no network)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-staffphoto-')
sys.stdout.reconfigure(encoding='utf-8')

import chatbot_runtime  # noqa: E402
import staff_requests as sr  # noqa: E402

fails, passed_on = [], []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


async def fake_relay(req):
    passed_on.append(req['answer'])


chatbot_runtime.relay_staff_answer = fake_relay
chatbot_runtime.record_customer_message = lambda *a, **k: None
CFG = {'id': 'b1', 'staff_contact': json.dumps({'account_id': 'acc', 'chat_id': '9', 'chat_type': 'private'})}


def open_one():
    return sr.create(
        bot_id='b1', channel='telegram', account_id='acc', customer_chat_id='c', customer_chat_type='private',
        customer_user_id='c', customer_name='Lan', customer_message_id='', staff_chat_id='9',
        staff_chat_type='private', question='Lịch thứ 7?',
    )  # fmt: skip


async def says(text):
    taken = sr.on_staff_message(CFG, text, {'chat_id': '9', 'account_id': 'acc', 'user_name': 'Hoa'})
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    return taken


req = open_one()
for line in (
    r'[Người dùng gửi ảnh qua Telegram, gateway đã tải về: D:\brain\inbox\photo_1.jpg]',
    '[The user sent a file on Telegram, downloaded to: /srv/brain/inbox/lich.pdf]',
    '[Người dùng gửi một video qua Telegram]',
    '[Người dùng gửi một sticker 👍]',
):
    taken = asyncio.run(says(line))
    check(f'not an answer: {line[:48]}', taken is None and not passed_on, (taken, passed_on))
check('the question is still open', sr.get(req['id'])['status'] == 'open')
asyncio.run(says('[Người dùng gửi ảnh qua Telegram, gateway đã tải về: /srv/inbox/p.jpg]\ncòn 15h và 16h30'))
check('a caption is the answer, without the file line', passed_on == ['còn 15h và 16h30'], passed_on)
open_one()
asyncio.run(says('[gấp] còn 1 chỗ'))
check('words the staff put in brackets stay', passed_on[-1] == '[gấp] còn 1 chỗ', passed_on)

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_staff_photo_is_no_answer: all pass')
