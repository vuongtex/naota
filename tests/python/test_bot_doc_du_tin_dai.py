"""The bot reads a long message in a Zalo group all the way to its end.

    python tests/run.py bot_doc_du_tin_dai      (no network)

In a Zalo group the bot told chị Hoa "the end of your message was cut off" and asked again for
the surcharge, although she had written everything, the 1-2 million surcharge included. The group
context given to the bot kept only the first 300 characters of each earlier message, and hers ran
to about 470. The judge (should the bot speak up at all) also read only the first 400 characters
of the message it had to decide on.
"""

from _paths import SERVER  # noqa: E402  (also puts server/ on sys.path)
import contextlib
import os
import sys
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-tindai-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

import bot_memory  # noqa: E402
import chatbot_reply_policy  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import conversations  # noqa: E402

failed = []


def check(label, passed, detail=''):
    suffix = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + suffix)
    if not passed:
        failed.append(label)


NOW = time.time()
MARK_WORDS = '[…]'  # in the mark the group context puts after a shortened message


def store_group_message(chat, number, text, sender='Hoa', kind='customer'):
    return conversations.ghi_su_kien(
        {
            'channel': 'zalo_personal',
            'account_id': 'zp1',
            'account_name': 'Nick',
            'bot_id': '',
            'external_chat_id': chat,
            'chat_type': 'group',
            'chat_title': 'Nhóm ' + chat,
            'sender_type': kind,
            'sender_id': 'u-' + sender,
            'sender_name': sender,
            'text': text,
            'external_message_id': f'{chat}-{number}',
            'created_at': NOW - 1000 + number,
        }
    )


def group_context(chat, message_id):
    turn = {'chat_type': 'group', 'chat_id': chat, 'message_id': message_id}
    return chatbot_runtime.ngu_canh_nhom(turn, 'zalo_personal', 'zp1')


# ---- 1. the owner's own case ----
WEDDING_REQUEST = (
    'Chào em, chị muốn hỏi về gói tiệc cưới ngày 12/12 cho khoảng 30 bàn, thực đơn chị đã chọn bản '
    'số 2 có thêm món lẩu hải sản, nhà hàng có xe đưa đón khách từ đầu ngõ vào không, chị cần sân '
    'khấu nhỏ cho ban nhạc và một khu chụp ảnh có hoa tươi, bàn tiếp tân phía trước, phần trang trí '
    'bên chị gửi báo giá sau cũng được. Bên chị cũng cần phòng chờ cho cô dâu trang điểm từ sáng sớm '
    'và chỗ đỗ xe cho khoảng hai chục ô tô. Về phần phát sinh thì chị chấp nhận mức phụ thu 1-2 '
    'triệu nếu kéo dài thêm giờ.'
)
check(
    "(setup) chị Hoa's message is longer than 300 characters, like the real one",
    400 < len(WEDDING_REQUEST) < 600,
    len(WEDDING_REQUEST),
)
store_group_message('g1', 1, WEDDING_REQUEST)
store_group_message('g1', 2, '@Bot bên em báo giá giúp chị nhé', sender='Hoa')
context = group_context('g1', 'g1-2')
check(
    "the group context holds ALL of chị Hoa's message, the surcharge at its end included",
    'phụ thu 1-2 triệu nếu kéo dài thêm giờ' in context,
    context[-160:],
)
check(
    'a message kept whole carries no shortening mark',
    chatbot_reply_policy.clean_chat_text(WEDDING_REQUEST, 10000) in context
    and MARK_WORDS not in context,
)

# ---- 2. a VERY long message: shortened with a mark, and the bot is told not to say so ----
GUEST_LIST = 'Danh sách khách mời: ' + ', '.join(f'Khách số {n}' for n in range(600))
store_group_message('g2', 1, GUEST_LIST, sender='Hà')
store_group_message('g2', 2, 'câu hỏi đang hỏi', sender='Hà')
context = group_context('g2', 'g2-2')
kept_body = context.split(': ', 1)[1]
check(
    'a message over the cap keeps its first characters up to the cap, then a mark in brackets',
    kept_body.startswith(GUEST_LIST[: bot_memory.GROUP_EACH])
    and 0 < len(kept_body) - bot_memory.GROUP_EACH < 40
    and MARK_WORDS in kept_body[bot_memory.GROUP_EACH :]
    and kept_body.endswith(']'),
    kept_body[-60:],
)
check(
    'the cap per message is wide enough for an ordinary Zalo message (at least 2000 characters)',
    bot_memory.GROUP_EACH >= 2000,
)
group_prompt = chatbot_runtime.build_bot_prompt({'_ngu_canh_nhom': context})
group_section = group_prompt.split('=== EARLIER IN THIS GROUP ===')[1].split('\n===')[0]
explained = group_section.split('kind="group_chat"')[0]
mark_shown = '[' + kept_body.rsplit('[', 1)[1]
check(
    'the prompt section of the group chat holds the shortened message',
    mark_shown in group_section.split('kind="group_chat"')[1],
    group_section[-200:],
)
check(
    'the prompt explains the very mark the context uses as the system shortening, the message whole',
    mark_shown in explained and 'arrived whole' in explained,
    (mark_shown, explained[-240:]),
)

# ---- 3. many long messages: the NEWEST stay whole, the OLDEST go ----
for number in range(1, 31):
    store_group_message('g3', number, f'#{number} ' + ('chữ ' * 450), sender='An')
store_group_message('g3', 31, 'câu đang hỏi', sender='An')
context = group_context('g3', 'g3-31')
lines = context.split('\n')
check(
    'the whole block stays under its cap',
    len(context) <= bot_memory.GROUP_CHARS,
    len(context),
)
check(
    'the newest message before the question is still WHOLE',
    lines[-1].startswith('An: #30 ') and MARK_WORDS not in lines[-1],
    lines[-1][:20],
)
check(
    'past the cap the oldest messages are dropped',
    not any(line.startswith('An: #1 ') for line in lines) and len(lines) >= 6,
    len(lines),
)

# ---- 4. the judge sees the tail of a long message ----
late_question = 'Chào cả nhà, ' + 'chuyện phiếm ' * 60 + 'vậy giá phụ thu là bao nhiêu hả bot?'
check(
    '(setup) the question sits past character 400',
    late_question.index('giá phụ thu') > 400,
)
earlier = chatbot_reply_policy.Message(
    NOW - 5,
    'u2',
    'Hà',
    False,
    chatbot_reply_policy.clean_chat_text(WEDDING_REQUEST, chatbot_reply_policy.WINDOW_TEXT_MAX),
)
event = chatbot_reply_policy.Event(
    channel='zalo_personal',
    bot_id='b',
    chat_id='g4',
    chat_type='group',
    msg_id='m1',
    ts=NOW,
    text=late_question,
    sender_id='u1',
    sender_name='Hoa',
    sender_role='known',
    window=[earlier],
)
judge_prompt = chatbot_reply_policy.build_prompt(
    event,
    chatbot_reply_policy.BotProfile(bot_id='b', name='Bot', role_text='Trợ lý nhà hàng'),
    'none',
    chatbot_reply_policy.AddressResult('none', []),
    {},
    [],
    [],
)
check(
    'the judge sees the question at the end of a long message',
    'giá phụ thu là bao nhiêu' in judge_prompt,
)
check('and sees the whole earlier long message in the window', 'phụ thu 1-2 triệu' in judge_prompt)
policy_source = (SERVER / 'chatbot_reply_policy.py').read_text(encoding='utf-8')
check(
    'the window stores each message up to WINDOW_TEXT_MAX characters',
    'clean_chat_text(msg.text, WINDOW_TEXT_MAX)' in policy_source
    and chatbot_reply_policy.WINDOW_TEXT_MAX >= 800,
)

if failed:
    print(f'\nFAIL {len(failed)}: ' + ', '.join(failed))
    sys.exit(1)
print('\nOK - test_bot_doc_du_tin_dai: all pass')
