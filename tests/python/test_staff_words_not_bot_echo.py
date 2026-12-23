"""What staff or the owner type is never taken for the echo of the bot's own message.

    python tests/run.py staff_words_not_bot_echo
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os, sys, tempfile  # noqa: E401

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-botown-')
os.environ['NAOTA_REPLY_POLICY_SHADOW'] = '1'

import chat_files, zalo_personal_channel as zalo  # noqa: E401,E402

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


# ---- a person's own words are not the bot's echo
long_text = 'dạ em gửi anh bảng giá mới nhất của shop mình, áo thun 150.000đ, quần 300.000đ, giao trong ngày ạ'
for said, typed, same in (
    ('ok', 'ok em gửi rồi nhé', False),
    ('dạ em gửi anh rồi ạ', 'dạ', False),
    ('dạ  vâng', 'dạ vâng', True),
    (long_text, long_text[:85], True),
):
    chat_files.forget_all()
    chat_files.remember_sent('zalo_oa', 'u1', said)
    check(f'staff channel: "{typed[:20]}" after "{said[:20]}"', chat_files.is_own_echo('zalo_oa', 'u1', typed) is same)
    zalo._DA_GUI.clear()
    zalo.ghi_da_gui('n1', 'u1', said)
    check(f'personal Zalo: "{typed[:20]}" after "{said[:20]}"', zalo._la_tieng_vong('n1', 'u1', typed) is same)

# ---- the same after Naota wrote with a Zalo tool
import zalo_sent_ledger as ledger  # noqa: E402

for said, typed, same in (
    ('ok', 'ok em gửi rồi nhé', False),
    ('dạ em gửi anh rồi ạ', 'dạ', False),
    ('ok', 'ok', True),
    (long_text, long_text[:85], True),
):
    check(f'Zalo tool: "{typed[:20]}" after "{said[:20]}"', ledger._text_matches(said, typed) is same)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
