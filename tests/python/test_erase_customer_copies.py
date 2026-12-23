"""ERASING a customer also removes the COPIES of their chat: the bot's conversation in History, the
brain's daily conversation log, the bell notes that open their chat, the replies file the bot learned
from, cached words of their voice notes, and what a group still shows of them (list line, pins). Another
person's copies stay, even with the same short words, and so does a photo another message still uses.

    python tests/run.py erase_customer_copies

Offline, temp state folder and temp brain, fake chats only.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
import time
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-erase-copies-')
os.environ['NAOTA_STATE_DIR'] = STATE
sys.stdout.reconfigure(encoding='utf-8')

import chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402
import customer_rights  # noqa: E402
import inbox  # noqa: E402
import inbox_agent_chat  # noqa: E402
import localefmt  # noqa: E402
import sessions  # noqa: E402
import telegram_core  # noqa: E402
import zalo_voice_history  # noqa: E402
from routes import conversations as inbox_routes  # noqa: E402

failed = []


def check(label, passed, extra=''):
    print(('ok  ' if passed else 'FAIL ') + label + (f'  [{extra}]' if extra and not passed else ''))
    if not passed:
        failed.append(label)


BRAIN = Path(tempfile.mkdtemp(prefix='naota-erase-copies-brain-'))
(BRAIN / 'inbox').mkdir()
LOGS = BRAIN / 'memory' / 'conversations'
LOGS.mkdir(parents=True)
inbox_routes._DEPS = type('Deps', (), {'brain_root': staticmethod(lambda brain: str(BRAIN))})()
inbox_routes._brains_of = lambda chat: iter(['brain'])
ACCOUNT = 'acc1'
BOT = {'id': 'bot1', 'slug': 'shop', 'name': 'Shop', 'accounts': [ACCOUNT], 'brain': 'brain', 'agent': {'slug': 'sales'}}
chatbot_store.list_bots = lambda: [BOT]
store = sessions.SessionStore(Path(STATE) / 'history.db')
inbox_agent_chat.wire(
    inbox_agent_chat.Deps(
        answer=None, brain_root=lambda b: '', agent_file=lambda r, s: None, agent_key=lambda r, s, g: '',
        lesson_store=lambda c: None, sessions=lambda: store, turn_session=lambda k, a: '',
    )  # fmt: skip
)
telegram_core._deps = type('D', (), {'atomic_write': staticmethod(lambda p, t: Path(p).write_text(t, encoding='utf-8'))})
NOW = time.time()


def say(chat, text, sender='', name='', kind='private', who='customer', when=None, meta=None):
    return conversations.ghi_su_kien(
        {
            'channel': 'zalo_personal', 'account_id': ACCOUNT, 'bot_id': 'bot1', 'external_chat_id': chat,
            'chat_type': kind, 'sender_type': who, 'sender_id': sender, 'sender_name': name, 'text': text,
            'created_at': when, 'metadata': meta or {},
        }
    )['conversation_id']  # fmt: skip


def log_entry(when, asked, answered):
    moment = localefmt.now().fromtimestamp(when, localefmt.now().tzinfo)
    with (LOGS / f'{moment:%Y-%m-%d}.md').open('a', encoding='utf-8') as out:
        out.write(f'\n## {moment:%H:%M}\n**Bạn:** {asked}\n\n**Naota:** {answered}\n')


def exchange(sid, when, asked, answered, chat='', who='u-lan', name='Lan', kind='private'):
    """One bot turn as the live path leaves it: inbox rows, History rows, one entry in the daily log."""
    conv = say(chat or who, asked, who, name, kind, when=when)
    say(chat or who, answered, who='ai', kind=kind, when=when + 20)
    typed = f'[{name}] {asked}' if kind == 'group' else asked
    for role, text, at in (('user', typed, when + 1), ('assistant', answered, when + 19)):
        row = store.append_message(sid, role, text)
        store._write(lambda db, row=row, at=at: db.execute('UPDATE messages SET ts=? WHERE id=?', (at, row)))
    log_entry(when + 19, typed, answered)
    return conv


def session(key, title=None, remembered=True):
    sid = store.create_session(brain='brain', channel='bot:shop', title=title)
    if remembered:
        telegram_core.remember_sid({'key': key}, sid)
    return sid


# Lan's private chat: today's session, one rotated out since, and one from before Naota noted links.
s_old = session('', remembered=False)
s_rotated = session('bot:bot1:u-lan')
s_now = session('bot:bot1:u-lan')
exchange(s_old, NOW - 9 * 86400, 'Lan ở 12 Lê Lợi, phí ship bao nhiêu', 'Dạ chị Lan phí ship 30k ạ')
exchange(s_rotated, NOW - 5 * 86400, 'giao tới 12 Lê Lợi giúp Lan nhé', 'Dạ em giao tới 12 Lê Lợi ạ')
lan = exchange(s_now, NOW - 3600, 'ok', 'Dạ vâng chị Lan')
# Minh, the same words at the same time.
s_minh = session('bot:bot1:u-minh')
minh = exchange(s_minh, NOW - 3600, 'ok', 'Dạ vâng anh Minh', who='u-minh', name='Minh')
s_minh_old = session('', remembered=False)
exchange(s_minh_old, NOW - 5 * 86400, 'Minh cần 5 áo size M giao Huế', 'Dạ có ngay', who='u-minh', name='Minh')
# The owner's own chat that day is in the same log.
log_entry(NOW - 3600, 'ok', 'Đã ghi nhận việc của anh')
# A group both write in.
s_group = session('bot:bot1:g-1', title='Nhóm khách')
group = exchange(s_group, NOW - 1800, 'Shop ơi 12 Lê Lợi ship sao', 'Dạ 30k ạ', 'g-1', kind='group')
exchange(s_group, NOW - 1700, 'Mình hỏi size M còn không', 'Dạ còn ạ', 'g-1', 'u-minh', 'Minh', 'group')
photo = BRAIN / 'inbox' / 'shared.jpg'
photo.write_bytes(b'jpg')
mine = BRAIN / 'inbox' / 'lan.jpg'
mine.write_bytes(b'jpg')
say('g-1', f'[Người dùng gửi ảnh, đã tải về: {photo}]', 'u-minh', 'Minh', 'group')
VOICE = 'https://voice-aac-dl.zdn.vn/123/lan.aac'
last = say('g-1', 'Lan nhắn cuối ở 12 Lê Lợi', 'u-lan', 'Lan', 'group',
           meta={'quote': {'path': str(photo)}, 'own': str(mine), 'attachment': {'url': VOICE}})
last_id = conversations.tin_nhan(group)[-1]['id']
conversations.set_message_pin(group, last_id, 'pin')
first_minh = next(m for m in conversations.tin_nhan(group) if 'size M' in m['text'])
conversations.set_message_pin(group, first_minh['id'], 'pin')

for conv, text in ((lan, 'Bot Shop cần người thật: Lan'), (minh, 'Bot Shop cần người thật: Minh')):
    inbox.add(text, kind='system', source='chatbot', channel=f'chatbot-chat:{conv}')
inbox.add('Đơn nháp của Lan', kind='system', source='chatbot', dedup=f'order-draft-{lan}')
inbox.add('Việc nền xong', kind='report')
zalo_voice_history._write_cache({VOICE: {'text': '12 Lê Lợi', 'ts': 1}, VOICE + '2': {'text': 'khác', 'ts': 1}})
learned = BRAIN / chatbot_runtime.LEARN_DIR / 'sales.md'
entry = chatbot_runtime._learn_entry
chatbot_runtime._write_learned(learned, entry('Lan ở 12 Lê Lợi, phí ship bao nhiêu', '', 'Dạ chị Lan phí ship 30k ạ'), '', 'sales')
chatbot_runtime._write_learned(
    learned, entry('giao tới 12 Lê Lợi giúp Lan nhé', 'ship nội thành 30k', 'Dạ em giao tới 12 Lê Lợi ạ'), 'ship nội thành 30k', 'sales')
chatbot_runtime._write_learned(learned, entry('ok', '', 'Dạ vâng anh Minh'), '', 'sales')

customer_rights.erase(lan, lambda chat: [BRAIN])


def texts(sid):
    return [m['content'] for m in store.get_messages(sid)] if store.get_session(sid) else None


for label, sid in (("today's", s_now), ('the rotated', s_rotated), ('the oldest, unlinked', s_old)):
    check(f'{label} History chat of the bot with them is gone', texts(sid) is None, texts(sid))
check("another customer's History chats stay whole",
      len(texts(s_minh) or []) == 2 and len(texts(s_minh_old) or []) == 2, (texts(s_minh), texts(s_minh_old)))
left = texts(s_group) or []
check('the group chat in History loses only their part',
      not any('Lê Lợi' in t for t in left) and any('size M' in t for t in left) and len(left) == 2, left)
log = '\n'.join(p.read_text(encoding='utf-8') for p in LOGS.glob('*.md'))
check('the daily log no longer holds their exchanges', 'Lê Lợi' not in log and 'chị Lan' not in log, log)
check("the owner's and the other customer's log entries stay",
      'Đã ghi nhận việc của anh' in log and 'anh Minh' in log and 'size M giao Huế' in log and 'Dạ còn ạ' in log, log)
notes = json.dumps(inbox.danh_sach(50, include_hidden=True), ensure_ascii=False)
check('bell notes about them are gone, others stay', 'Lan' not in notes and 'Minh' in notes and 'Việc nền xong' in notes, notes)
cache = zalo_voice_history._read_cache()
check('the words of their voice notes are forgotten', VOICE not in cache and VOICE + '2' in cache, cache)
rules = learned.read_text(encoding='utf-8')
check('the learned replies no longer quote them', 'Lê Lợi' not in rules and 'chị Lan' not in rules, rules)
check("the owner's own order in that file is kept", 'ship nội thành 30k' in rules, rules)
check('a learned reply from another customer stays', 'anh Minh' in rules, rules)
shown = conversations.chi_tiet(group)
check('the group list line no longer shows their words', 'Lê Lợi' not in shown['last_message'], shown['last_message'])
pins = conversations.pins_of(group)
check('their pinned message is gone, the other pin stays', len(pins) == 1 and 'size M' in pins[0]['text'], pins)
check('a photo another person still has in the chat stays', photo.exists())
check('a photo only they had is deleted', not mine.exists())
check('no link to their History chats is left', not any('u-lan' in k for k in telegram_core.SID_MAP), telegram_core.SID_MAP)
kept_links = (Path(STATE) / 'bot_chat_sessions.jsonl').read_text(encoding='utf-8')
check('the link file forgets them and keeps others', 'u-lan' not in kept_links and 'u-minh' in kept_links, kept_links)

# ---- words and file names that somebody else used too
import customer_traces  # noqa: E402

asked = 'cho em hỏi áo khoác xanh còn size M không ạ'
real_lookup = conversations.customer_texts_between
conversations.customer_texts_between = lambda _start, _end: ['Chào shop, ' + asked + ' với giá bao nhiêu']
words = customer_traces.Words([{'text': asked, 'created_at': 1000.0, 'sender_type': 'customer'}])
check(
    'a longer question of somebody else that holds the same words stays in History',
    not words.own_exchange('Chào shop, ' + asked + ' với giá bao nhiêu', 1010.0, 'Dạ còn ạ'),
)
conversations.customer_texts_between = real_lookup
seen = []
real_names, conversations.names_file = conversations.names_file, lambda name: seen.append(name) or False
check(
    'a file is looked up by its whole path, not by a name many phones use',
    not any(map(conversations.names_file, customer_rights._spellings('D:/kho/zalo/1/image.jpg')))
    and all(name.endswith('image.jpg') and len(name) > len('image.jpg') for name in seen),
    seen,
)
conversations.names_file = real_names

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_erase_customer_copies: all pass')
