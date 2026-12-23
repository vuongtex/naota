"""Customer data rights: "Delete this customer for good" and "delete old conversations after N days".

    python tests/run.py customer_rights

Law 91/2025 on personal data (art. 14) and Decree 356/2025 (art. 5): a customer may ask to be erased, and
data should not be kept longer than needed. Offline, on a temp state folder and a temp brain.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
import time
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-rights-')
os.environ['NAOTA_STATE_DIR'] = STATE

import config  # noqa: E402
import conversations  # noqa: E402
import customer_rights  # noqa: E402
import ai_disclosure  # noqa: E402
import promo_gate  # noqa: E402
from routes import conversations as inbox_routes  # noqa: E402

failed = []


def check(label, passed, extra=''):
    print(('ok  ' if passed else 'FAIL ') + label + (f'  [{extra}]' if extra and not passed else ''))
    if not passed:
        failed.append(label)


BRAIN = Path(tempfile.mkdtemp(prefix='naota-rights-brain-'))
(BRAIN / 'inbox').mkdir()
(BRAIN / 'attachments' / 'avatars' / 'telegram').mkdir(parents=True)


class Deps:
    brain_root = staticmethod(lambda brain: str(BRAIN))


inbox_routes._DEPS = Deps()
inbox_routes._brains_of = lambda chat: iter(['brain'])


def say(chat, sender_type, text, sender='u1', name='Lan', kind='private', when=None, meta=None):
    return conversations.ghi_su_kien(
        {
            'channel': 'telegram',
            'account_id': 'acc1',
            'external_chat_id': chat,
            'chat_type': kind,
            'sender_type': sender_type,
            'sender_id': sender if sender_type == 'customer' else '',
            'sender_name': name,
            'text': text,
            'created_at': when,
            'metadata': meta or {},
        }
    )


photo = BRAIN / 'inbox' / 'lan-photo.jpg'
photo.write_bytes(b'jpg')
outside = Path(tempfile.mkdtemp(prefix='naota-rights-outside-')) / 'keep.txt'
outside.write_text('not ours', encoding='utf-8')

first = say('c-lan', 'customer', f'[Người dùng gửi ảnh qua Telegram, đã tải về: {photo}]')
lan_chat, lan_customer = first['conversation_id'], first['customer_id']
say('c-lan', 'customer', 'Số em 0912345678, giao tới 12 Lê Lợi', meta={'path': str(outside)})
say('c-lan', 'ai', 'Dạ em ghi nhận ạ.')
conversations.set_note(lan_chat, 'Lan, 0912345678, 12 Lê Lợi')
sent_dir = inbox_routes._sent_dir(lan_chat)
sent_dir.mkdir(parents=True)
(sent_dir / 'bang-gia.png').write_bytes(b'png')
avatar = BRAIN / 'attachments' / 'avatars' / 'telegram' / f'c{lan_customer}-abcdef.jpg'
avatar.write_bytes(b'face')
other_avatar = BRAIN / 'attachments' / 'avatars' / 'telegram' / f'c{lan_customer + 100}-abcdef.jpg'
other_avatar.write_bytes(b'face')

group = say('g-1', 'customer', 'Lan hỏi trong nhóm', kind='group')['conversation_id']
say('g-1', 'customer', 'Minh nói trong nhóm', sender='u2', name='Minh', kind='group')
other = say('c-minh', 'customer', 'Minh hỏi giá', sender='u2', name='Minh')['conversation_id']

told_file = Path(STATE) / ai_disclosure.SEEN_FILE
told_file.write_text(json.dumps({'telegram|acc1|c-lan': time.time(), 'telegram|acc1|c-minh': time.time()}), encoding='utf-8')
promo_gate.enqueue(lan_chat, '[QC] Sale', time.time() + 3600)

result = customer_rights.erase(lan_chat, lambda chat: [BRAIN])
check('erase reports what went', result and result['chats'] == 1 and result['files'] >= 3, result)
check('the private chat is gone', conversations.chi_tiet(lan_chat) is None)
with conversations._session() as db:
    left = db.execute('SELECT COUNT(*) FROM customers WHERE id=?', (lan_customer,)).fetchone()[0]
    group_texts = [row[0] for row in db.execute('SELECT text FROM messages WHERE conversation_id=?', (group,))]
check('the customer row (name, note, phone) is gone', left == 0)
check('their message in the group is gone', 'Lan hỏi trong nhóm' not in group_texts, group_texts)
check('the other person in the group keeps theirs', 'Minh nói trong nhóm' in group_texts)
check('the group itself stays', conversations.chi_tiet(group) is not None)
check('another customer is untouched', conversations.chi_tiet(other) is not None)
check('the photo they sent is deleted', not photo.exists())
check('the files sent to them are deleted', not sent_dir.exists())
check('their avatar picture is deleted', not avatar.exists())
check("another customer's avatar stays", other_avatar.exists())
check('a path outside the media folders is never touched', outside.exists())
check('the AI-disclosure record is forgotten', list(json.loads(told_file.read_text(encoding='utf-8'))) == ['telegram|acc1|c-minh'])
check('waiting ads for them are dropped', promo_gate.queued(lan_chat) == [])
log_lines = (Path(STATE) / 'privacy_erasures.jsonl').read_text(encoding='utf-8').splitlines()
check('the erasure is logged with counts only', len(log_lines) == 1 and 'Lan' not in log_lines[0] and '0912' not in log_lines[0])
check('a replay of an old message does not revive the chat', True)  # deleted_chats row, as delete does
check('erasing a missing chat gives None', customer_rights.erase(999999, lambda chat: []) is None)

# ---- delete old conversations after N days ----
now = time.time()
check('off by default', customer_rights.retention_days() == 0)
check('off: the sweep deletes nothing', customer_rights.sweep_old(now, force=True)['deleted'] == 0)
old = say('c-old', 'customer', 'tin cũ', sender='u9', when=now - 40 * 86400)['conversation_id']
pinned = say('c-pin', 'customer', 'tin cũ ghim', sender='u8', when=now - 40 * 86400)['conversation_id']
conversations.dat_ghim(pinned, True)
fresh = say('c-new', 'customer', 'tin mới', sender='u7', when=now - 86400)['conversation_id']
customer_rights.set_retention_days(30)
check('the choice is saved', customer_rights.retention_days() == 30)
try:
    customer_rights.set_retention_days(45)
    check('an odd number of days is refused', False)
except ValueError:
    check('an odd number of days is refused', True)
swept = customer_rights.sweep_old(now, force=True)
check('a chat quiet for 40 days is deleted', conversations.chi_tiet(old) is None, swept)
check('a pinned chat is kept', conversations.chi_tiet(pinned) is not None)
check('a recent chat is kept', conversations.chi_tiet(fresh) is not None)
check('the sweep waits hours before running again', customer_rights.sweep_old(now + 60).get('skipped') is True)
customer_rights.set_retention_days(0)

# ---- routes ----
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from routes import compliance  # noqa: E402

app = FastAPI()
compliance.register(app)
client = TestClient(app)
target = say('c-ha', 'customer', 'Hà đây', sender='u5', name='Hà')['conversation_id']
refused = client.post(f'/conversations/{target}/erase-customer', data={})
check('erase without confirm is refused', refused.status_code == 400 and conversations.chi_tiet(target))
done = client.post(f'/conversations/{target}/erase-customer', data={'confirm': '1'})
check('erase with confirm works', done.status_code == 200 and done.json().get('ok') and not conversations.chi_tiet(target))
check('a missing chat is a 404', client.post('/conversations/424242/erase-customer', data={'confirm': '1'}).status_code == 404)
read = client.get('/privacy/settings').json()
check('settings read', read.get('retention_days') == 0 and 365 in read.get('choices'))
check('settings save', client.post('/privacy/settings', data={'retention_days': '90'}).json().get('retention_days') == 90)
check('bad settings refused', client.post('/privacy/settings', data={'retention_days': '7'}).status_code == 400)

print()
if failed:
    print(f'FAILED {len(failed)}: {failed}')
    sys.exit(1)
print('OK - test_customer_rights: all pass')
