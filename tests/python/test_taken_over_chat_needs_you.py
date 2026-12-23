"""The owner took over a private chat and the customer writes again: the chat shows under "Needs you"
until the owner opens it or replies. Drives the real inbox list route.

    python tests/run.py taken_over_chat_needs_you
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

STATE = tempfile.mkdtemp(prefix='naota-takenover-')
os.environ['NAOTA_STATE_DIR'] = STATE
sys.stdout.reconfigure(encoding='utf-8')

import chatbot_store  # noqa: E402
import conversations  # noqa: E402
from routes import conversations as inbox_routes  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:300]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


BOT = {'id': 'b1', 'name': 'Lan', 'audience': 'all', 'groups': [], 'people': [], 'blocked': [], 'accounts': []}
chatbot_store.get_bot = lambda bot_id: BOT if bot_id == 'b1' else None
inbox_routes._DEPS = type(
    'Deps', (), {'bot_status': staticmethod(lambda b: {'running': True}), 'pending': None, 'brain_root': None}
)()


def say(chat, text, who='customer', kind='private'):
    return conversations.ghi_su_kien(
        {
            'channel': 'telegram', 'account_id': 'acc1', 'bot_id': 'b1', 'external_chat_id': chat, 'chat_type': kind,
            'sender_type': who, 'sender_id': 'u' + chat, 'sender_name': 'Khách', 'text': text,
        }
    )['conversation_id']  # fmt: skip


def who(conv):
    row = conversations.chi_tiet(conv)
    state = inbox_routes._WhoResolver(set()).state_of(row)
    return state['who'], state['who_code']


chat = say('c1', 'Còn hàng không?')
conversations.dat_che_do(chat, 'human')
say('c1', 'Còn em nhé', who='owner')
conversations.danh_dau_da_doc(chat)
check('taken over and answered: the owner is handling it', who(chat) == ('owner', 'you'), who(chat))
say('c1', 'Vậy lấy 2 cái, giao chiều nay được không?')
check('the customer writes again: it needs you', who(chat) == ('you', 'waiting_you'), who(chat))
conversations.danh_dau_da_doc(chat)
check('the owner opened it: no longer nagging', who(chat) == ('owner', 'you'), who(chat))
say('c1', 'Alo shop')
say('c1', 'Được chị ơi', who='owner')
check('the owner answered: handled', who(chat) == ('owner', 'you'), who(chat))
say('c1', 'X đã đồng ý kết bạn')
check('a friend notice is nobody waiting', who(chat) == ('owner', 'you'), who(chat))

group = say('g1', 'mọi người ơi', kind='group')
conversations.dat_che_do(group, 'human')
say('g1', 'mai họp nhé', kind='group')
check('a taken-over group does not nag on every message', who(group) == ('owner', 'you'), who(group))
bot_chat = say('c2', 'Giá sao?')
check('a chat the running bot handles is unchanged', who(bot_chat) == ('ai', 'ai'), who(bot_chat))

print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_taken_over_chat_needs_you: all pass')
