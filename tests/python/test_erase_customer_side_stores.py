"""ERASING a customer also clears the stores next to the inbox: questions sent to the staff, what the
group judge kept, and the owner's private talk with the agent about them. Another customer's rows and a
group's shared settings stay.

    python tests/run.py erase_customer_side_stores

Law 91/2025 on personal data (art. 14). Offline, temp state folder, fake chats only.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
import time
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-erase-side-')
os.environ['NAOTA_STATE_DIR'] = STATE

import chatbot_reply_policy_store as judge  # noqa: E402
import conversations  # noqa: E402
import customer_rights  # noqa: E402
import inbox_agent_chat  # noqa: E402
import sessions  # noqa: E402
import staff_requests  # noqa: E402
import telegram_core  # noqa: E402

failed = []
sys.stdout.reconfigure(encoding='utf-8')


def check(label, passed, extra=''):
    print(('ok  ' if passed else 'FAIL ') + label + (f'  [{extra}]' if extra and not passed else ''))
    if not passed:
        failed.append(label)


def say(chat, text, sender='u-lan', name='Lan', kind='private', who='customer'):
    return conversations.ghi_su_kien(
        {
            'channel': 'telegram',
            'account_id': 'acc1',
            'bot_id': 'bot1',
            'external_chat_id': chat,
            'chat_type': kind,
            'sender_type': who,
            'sender_id': sender if who == 'customer' else '',
            'sender_name': name,
            'text': text,
        }
    )['conversation_id']


lan = say('u-lan', 'Đơn của Lan ở 12 Lê Lợi còn không?')
minh = say('u-minh', 'Minh hỏi giá', sender='u-minh', name='Minh')
group = say('g-1', 'Lan hỏi trong nhóm: ship 12 Lê Lợi bao nhiêu', kind='group')
say('g-1', 'Minh hỏi trong nhóm: còn size M không', sender='u-minh', name='Minh', kind='group')


# ---- questions the bot sent to the staff ----
def ask(chat, uid, name, question, account='acc1', kind='private'):
    return staff_requests.create(
        bot_id='bot1', channel='telegram', account_id=account, customer_chat_id=chat,
        customer_chat_type=kind, customer_user_id=uid, customer_name=name, customer_message_id='m1',
        staff_chat_id='staff-1', staff_chat_type='private', question=question,
    )  # fmt: skip


lan_open = ask('u-lan', 'u-lan', 'Lan', 'Đơn 12 Lê Lợi giao chưa?')
lan_done = ask('u-lan', 'u-lan', 'Lan', 'Còn áo đỏ không?')
staff_requests.claim(lan_done['id'], 'còn 3 cái')
lan_group = ask('g-1', 'u-lan', 'Lan', 'Ship 12 Lê Lợi?', kind='group')
minh_open = ask('u-minh', 'u-minh', 'Minh', 'Giá sỉ?')
minh_group = ask('g-1', 'u-minh', 'Minh', 'Size M?', kind='group')
same_id_elsewhere = ask('u-lan', 'u-lan', 'Khác', 'Tài khoản khác', account='acc2')
staff_chat = say('staff-1', staff_requests.staff_message(lan_open['code'], 'Lan', 'Đơn 12 Lê Lợi giao chưa?'), who='ai')
say('staff-1', staff_requests.staff_message(minh_open['code'], 'Minh', 'Giá sỉ?'), who='ai')


# ---- what the group judge kept ----
def judged(chat, uid, text, label=''):
    row = judge.log_decision(
        {'bot_id': 'bot1', 'chat_id': chat, 'text': text, 'sender': uid, 'sender_id': uid, 'verdict': 'silent'}
    )
    if label:
        judge.set_label(row, label, 1.0)
        judge.add_case('bot1', chat, text, {}, 'reply', 'label', 'owner', 1.0, decision_id=row)
    return row


lan_case = judged('g-1', 'u-lan', 'Lan hỏi trong nhóm: ship 12 Lê Lợi bao nhiêu', 'missed')
minh_case = judged('g-1', 'u-minh', 'Minh hỏi trong nhóm: còn size M không', 'missed')
judged('u-lan', 'u-lan', 'Đơn của Lan ở 12 Lê Lợi còn không?')
judge.add_watch(lan_case, 'bot1', 'g-1', time.time() + 600, 5)
judge.set_open_question('bot1', 'g-1', 'u-lan', 'bot')
judge.set_open_question('bot1', 'g-1', 'u-minh', 'bot')
judge.adjust_offset('bot1', 'g-1', -0.1)
judge.add_lesson('bot1', 'Nhóm này hỏi ship thì trả lời')
# A case whose decision was already cleaned up is recognised by its words.
judge.add_case('bot1', 'g-1', 'Lan hỏi trong nhóm: ship 12 Lê Lợi bao nhiêu', {}, 'reply', 'x', 'owner', 1.0)
judge.log_change(
    {'bot_id': 'bot1', 'actor': 'owner', 'op': 'add_case', 'target': 'case:9',
     'after': {'id': 9, 'text': 'Lan hỏi trong nhóm: ship 12 Lê Lợi bao nhiêu', 'chat_id': 'g-1'}}
)  # fmt: skip
judge.log_change({'bot_id': 'bot1', 'actor': 'owner', 'op': 'tuning', 'target': 'threshold', 'after': '0.6'})

# ---- the owner's talk with the agent ----
store = sessions.SessionStore(Path(STATE) / 'talks.db')
dropped = []
inbox_agent_chat.wire(
    inbox_agent_chat.Deps(
        answer=None, brain_root=lambda b: '', agent_file=lambda r, s: None, agent_key=lambda r, s, g: '',
        lesson_store=lambda c: None, sessions=lambda: store, turn_session=lambda k, a: '',
        drop_session=dropped.append,
    )  # fmt: skip
)


def talk(conv, text, slug='sales'):
    sid = store.create_session(brain='brain', channel=f'inbox@{slug}', title='Bàn về khách')
    store.append_message(sid, 'user', f'[CUSTOMER CHAT: {text}]\n\ntrả lời sao')
    return sid


lan_talk, lan_old_talk, minh_talk = talk(lan, '12 Lê Lợi'), talk(lan, 'cũ', 'old'), talk(minh, 'giá')
conversations._set_meta_key(lan, inbox_agent_chat.STATE_KEY, {'sid': lan_talk, 'slug': 'sales'})
conversations._set_meta_key(minh, inbox_agent_chat.STATE_KEY, {'sid': minh_talk, 'slug': 'sales'})
telegram_core._deps = type('D', (), {'atomic_write': staticmethod(lambda p, t: Path(p).write_text(t, encoding='utf-8'))})
telegram_core.SID_MAP.update(
    {f'inbox:{lan}@old': lan_old_talk, f'inbox:{lan}@sales': lan_talk, f'inbox:{minh}@sales': minh_talk,
     f'inbox:{lan}9@sales': 'someone-else'}
)  # fmt: skip

result = customer_rights.erase(lan, lambda chat: [])
check('the erase ran', bool(result), result)

check('open and answered staff questions about them are gone',
      not staff_requests.get(lan_open['id']) and not staff_requests.get(lan_done['id']))
check('their question asked inside a group is gone too', not staff_requests.get(lan_group['id']))
check("another customer's staff questions stay",
      staff_requests.get(minh_open['id']) and staff_requests.get(minh_group['id']))
check('the same id on another channel account is not touched', bool(staff_requests.get(same_id_elsewhere['id'])))
staff_texts = [m['text'] for m in conversations.tin_nhan(staff_chat)]
check("the question's copy in the staff chat is gone, others stay",
      not any('Lê Lợi' in t for t in staff_texts) and any('Giá sỉ' in t for t in staff_texts), staff_texts)
check('the staff chat list line no longer quotes it', 'Lê Lợi' not in conversations.chi_tiet(staff_chat)['last_message'])

rows = judge.recent_decisions('bot1', limit=50)
check('the judge forgot their messages, in the group and in private', not any(r['sender_id'] == 'u-lan' for r in rows), rows)
check("the judge keeps the other person's", any(r['id'] == minh_case for r in rows))
cases = judge.list_cases('bot1')
check('cases learned from their words are gone', not any('Lê Lợi' in c['text'] for c in cases), cases)
check("cases from the other person's words stay", any('size M' in c['text'] for c in cases))
check('the change log no longer quotes them', not any('Lê Lợi' in str(c['after']) for c in judge.list_changes('bot1')))
check('an unrelated change stays', any(c['op'] == 'tuning' for c in judge.list_changes('bot1')))
check("the group's shared threshold and lessons stay",
      judge.get_offset('bot1', 'g-1') < 0 and len(judge.list_lessons('bot1')) == 1)
check('only their waiting question is dropped',
      not judge.claim_open_question('bot1', 'g-1', 'u-lan', 'k', time.time() + 1, 3600)
      and judge.claim_open_question('bot1', 'g-1', 'u-minh', 'k', time.time() + 1, 3600) == 'bot')

check("the owner's talk about them is gone", store.get_session(lan_talk) is None)
check('a talk held with an earlier agent is gone too', store.get_session(lan_old_talk) is None)
check('the talk about another customer stays', store.get_session(minh_talk) is not None)
check('the rest kept for those talks is dropped with them', sorted(dropped) == sorted([lan_talk, lan_old_talk]), dropped)
check('no link to the erased talks is left',
      [k for k in telegram_core.SID_MAP if k.startswith('inbox:')] == [f'inbox:{minh}@sales', f'inbox:{lan}9@sales'],
      telegram_core.SID_MAP)

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_erase_customer_side_stores: all pass')
