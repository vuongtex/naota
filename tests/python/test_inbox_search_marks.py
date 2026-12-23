"""The inbox search box finds people however their name is typed: any case, with or without marks.

    python tests/python/test_inbox_search_marks.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile, unicodedata
from pathlib import Path

STATE_DIR = tempfile.mkdtemp(prefix='naota-inbox-marks-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import conversations  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{detail}]'))
    if not passed:
        failures.append(label)


if STATE_DIR not in str(conversations.DB_PATH):
    print(f'FAIL inbox store sits outside the temp folder: {conversations.DB_PATH}. STOP.')
    sys.exit(1)

ACCOUNT = 'telegram:1'
db = conversations._conn()
db.execute(
    "INSERT INTO channel_accounts VALUES(?, 'telegram', '1', 'Shop', '', 'active', 1, 1)", (ACCOUNT,)
)


def add_chat(name, message='', title='', phone=''):
    number = db.execute('SELECT COUNT(*) FROM conversations').fetchone()[0] + 1
    person = db.execute(
        'INSERT INTO customers(channel_account_id, external_user_id, name, phone, created_at,'
        ' updated_at) VALUES(?, ?, ?, ?, 1, 1)',
        (ACCOUNT, f'u{number}', name, phone),
    ).lastrowid
    db.execute(
        'INSERT INTO conversations(channel_account_id, customer_id, external_chat_id, title,'
        ' last_message, last_message_at, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?, 1, 1)',
        (ACCOUNT, person, f'x{number}', title, message, number),
    )
    db.commit()


def found(q, **more):
    rows = conversations.danh_sach(q=q, account_ids=[ACCOUNT], **more)
    return [row['customer_name'] for row in rows]


KHANH = 'Đặng Quốc Khánh'
SPLIT = unicodedata.normalize('NFD', 'Lê Thị Huyền')
add_chat(KHANH, 'Chào shop')
add_chat('Trần Thị Mận', 'Còn ÁO size M không?', phone='0912345678')
add_chat('Peña', 'giảm 50% nhé', title='Nhóm Đồ Gỗ')
add_chat('zoe_zz', r'50 cái, mã [A*1]? hay c:\zz')
add_chat(SPLIT)

for typed in ('đặng quốc', 'dang quoc', 'ĐẶNG', 'DANG QUOC', 'Đặng Quốc Khánh', 'quoc kh', ' đặng '):
    check(f'"{typed}" finds the customer', found(typed) == [KHANH], found(typed))
check('letters in between are not skipped', found('dang khanh') == [], found('dang khanh'))
check('another letter is not taken for a mark', found('dong quoc') == [], found('dong quoc'))
check('the last message, without marks', found('ao size') == ['Trần Thị Mận'], found('ao size'))
check('a group title, without marks', found('do go') == ['Peña'], found('do go'))
check('letters of other languages ignore case', found('PEÑA') == ['Peña'], found('PEÑA'))
check('text stored with separate marks, typed the same way', found(SPLIT) == [SPLIT], found(SPLIT))
check('a phone number with spaces', found('0912 345') == ['Trần Thị Mận'], found('0912 345'))

for typed, wanted in (
    ('50%', ['Peña']),
    ('%', ['Peña']),
    ('_', ['zoe_zz']),
    ('e_z', ['zoe_zz']),
    ('q_c', []),
    ('[a*1]?', ['zoe_zz']),
    ('c:\\z', ['zoe_zz']),
    ('*', ['zoe_zz']),
    ("'", []),
):
    check(f'sign kept as typed: {typed}', found(typed) == wanted, found(typed))
check('very long input is answered', found('đá ' * 30_000) == [])

# Paging and the total count the same rows.
for number in range(45):
    add_chat(f'Nguyễn Văn {number:02d}')
pages = [found('nguyen van', limit=20, offset=skip) for skip in (0, 20, 40, 60)]
check('page sizes', [len(page) for page in pages] == [20, 20, 5, 0], pages)
check('no row twice, newest first', sum(pages, []) == [f'Nguyễn Văn {n:02d}' for n in range(44, -1, -1)])
total = len(conversations.state_rows(q='nguyen van', account_ids=[ACCOUNT]))
check('the total matches the pages', total == 45, total)

# 40,000 chats: names are found in a time that nobody notices (about 0.05 s here; the limit
# only catches a search that has become many times slower).
import time  # noqa: E402

db.executemany(
    'INSERT INTO conversations(channel_account_id, external_chat_id, last_message,'
    ' last_message_at, created_at, updated_at) VALUES(?, ?, ?, 0, 1, 1)',
    ((ACCOUNT, f'many{n}', f'Anh chị cho em hỏi giá sản phẩm số {n} bao nhiêu ạ') for n in range(40_000)),
)
db.commit()
took = []
for typed in ('đặng quốc', 'dang quoc', 'ai oi'):
    start = time.perf_counter()
    found(typed)
    took.append(time.perf_counter() - start)
check('40,000 chats are searched quickly', max(took) < 2, took)

conversations._forget_connection()
print(f'{len(failures)} failed')
sys.exit(1 if failures else 0)
