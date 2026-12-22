"""Document search for a bot uses what the customer typed, not the notes Naota appends to the turn.

    python tests/run.py grounding_naota_note      (offline)

Why: on a personal Zalo account, messages that arrive while the owner is typing by hand are held and later given to
the bot with a note at the end ("[Ghi chú của Naota, không phải lời khách: ...]", built by
`zalo_personal_channel.gop_cho_chu`). That note is meant for the model only. When its thirty-odd words were searched
together with the question, the question sank under the relevance floor and the bot claimed it knew nothing about a
class schedule that sat right in its documents.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-ground-note-')

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import chatbot_grounding as grounding  # noqa: E402
import zalo_personal_channel as zalo  # noqa: E402

red = []


def check(label, passed, detail=''):
    extra = f'  {detail}' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + extra)
    if not passed:
        red.append(label)


SCHEDULE_DOC = """# Lịch học và giá

## Kỹ Năng 1

Lớp Kỹ Năng 1 khai giảng ngày 09-10/01/2027 tại Hà Nội, học phí 3.500.000đ.
Lớp Kỹ Năng 1 tiếp theo ngày 20-21/02/2027 tại TP.HCM.

## Giao Tiếp 2

Lớp Giao Tiếp 2 khai giảng ngày 15/03/2027 tại Đà Nẵng.
"""
RULES_DOC = '# Nội quy lớp\n\nHọc viên đến đúng giờ, tắt điện thoại, mặc trang phục lịch sự.\n'
DOCS = {'wiki/lich-hoc.md': SCHEDULE_DOC, 'wiki/noi-quy.md': RULES_DOC}

brain = Path(tempfile.mkdtemp(prefix='naota-ground-brain-'))
for rel, body in DOCS.items():
    (brain / rel).parent.mkdir(parents=True, exist_ok=True)
    (brain / rel).write_text(body, encoding='utf-8')
allowed = tuple(DOCS)


def search(text):
    return grounding.thu_thap(brain, text, 4, None, None, allowed)


ASKED = 'A chưa thấy lịch kỹ năng 1'
NOTE_ONLY = '[Ghi chú của Naota, không phải lời khách: khách gửi kèm một file.]'
clock = time.time()


def customer_message(**changes):
    message = {
        'external_chat_id': 't1',
        'sender_id': 'u1',
        'chat_type': 'private',
        'message_type': 'text',
        'text': ASKED,
        'created_at': clock - 30,
        'external_message_id': 'm1',
        'metadata': {},
    }
    message.update(changes)
    return message


# ---- the held turn, built the way the Zalo channel builds it ----
held_turn = zalo.gop_cho_chu([customer_message()], cho=600, tay=clock - 700)['text']
check(
    'the held turn is the question followed by the hand-over note',
    held_turn.startswith(ASKED) and '[Ghi chú của Naota' in held_turn,
    held_turn,
)

bare = search(ASKED)
with_note = search(held_turn)
# Red on origin/main as well (1.170.0): the bare question does not reach lich-hoc.md there either.
check(
    'the question alone finds the schedule document',
    bare['co'] and 'wiki/lich-hoc.md' in bare['nguon'],
    str(bare)[:200],
)
check(
    'adding the note changes nothing: same sources, same excerpt',
    with_note['co'] and with_note['nguon'] == bare['nguon'] and with_note['khoi'] == bare['khoi'],
    str(with_note)[:200],
)

# ---- other notes Naota writes are removed the same way ----
attachment = customer_message(
    message_type='file',
    text='[file]',
    external_message_id='m2',
    metadata={'attachment': {'name': 'bao-gia.pdf'}},
)
file_turn = zalo.gop_cho_chu([customer_message(), attachment], cho=600, tay=0)['text']
words = grounding.customer_words(file_turn)
check(
    'the note listing an attached file is dropped as well',
    words.startswith(ASKED) and 'Ghi chú của Naota' not in words,
    words,
)
photo_line = '[Kèm ảnh khách gửi lúc 16:28 trong cuộc chat này, có thể liên quan tới tin trên]'
check(
    'the line about an earlier photo is not part of the search',
    grounding.customer_words(f'{ASKED}\n{photo_line}') == ASKED,
)

# ---- the customer's own text is left alone ----
own_brackets = 'cho hỏi [lớp Kỹ Năng 1] còn chỗ không'
check('brackets the customer typed are kept', grounding.customer_words(own_brackets) == own_brackets)
inline_mention = 'bạn em bảo [Ghi chú của Naota là gì vậy'
check(
    'a note-like phrase inside a sentence is kept: only whole note lines go',
    grounding.customer_words(inline_mention) == inline_mention,
)
check(
    'a turn made of the note alone leaves nothing to search and finds nothing',
    grounding.customer_words(NOTE_ONLY) == ''
    and search(NOTE_ONLY) == {'co': False, 'khoi': '', 'nguon': []},
)
check(
    'None and the empty string come back empty',
    grounding.customer_words(None) == '' and grounding.customer_words('') == '',
)

print()
if red:
    print(f'RED {len(red)}: ' + ', '.join(red))
    sys.exit(1)
print('All green.')
