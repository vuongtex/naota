"""Để chính model của bot báo rằng lượt này cần một người của shop vào.

Lúc đầu một lượt chỉ bị coi là "bí" (tab "Bot bí", chuông "cần người") khi câu trả lời có một cụm
từ nằm trong danh sách cố định (`chatbot_runtime._DAU_BI`). Agent của shop nào nói kiểu khác, ví dụ
"Mình sẽ gửi cho quản lý", thì không vào tab và cũng không rung chuông. Nay model tự quyết ngay trong
lượt trả lời, cùng engine, cùng model, không thêm lời gọi và không thêm cài đặt nào.

Ba mảnh ghép:
  - `PROMPT_HINT` được gắn vào prompt của mọi bot. Khi cần người, model vẫn viết câu trả lời cho
    khách như thường, rồi thêm một dòng ẩn ở cuối: `<!-- NAOTA_NEED_HUMAN: <lời nhắn cho chủ> -->`.
  - `pick` gỡ sạch các dấu đó khỏi câu trả lời (trên mọi kênh, khách không bao giờ thấy) và lấy
    lời nhắn đầu tiên cho chủ.
  - runtime của chatbot đánh dấu lượt là bí và rung chuông cho chủ kèm lời nhắn.

Agent nào không bao giờ viết dấu thì danh sách cụm từ cũ vẫn chạy làm đường dự phòng."""

import re
from typing import Any

TAG = 'NAOTA_NEED_HUMAN'
# Lời nhắn cho chủ dài nhất bao nhiêu ký tự.
NOTE_MAX = 500

_FLAGS = re.I | re.S

# Tên dấu, nhận cả khi model viết lệch: "NAOTA NEED HUMAN", "naota-need-human"...
_TAG_NAME = r'NAOTA[ _-]?NEED[ _-]?HUMAN'
# Phần đứng trước tên, có thể không có: một dấu ` rồi `<!--` với một tới ba gạch.
_LEAD_IN = r'`?(?:<!-{1,3}\s*)?'
_OPTIONAL_COLON = r'\s*:?'

# Một dấu đóng đủ. Chỉ kết thúc ở `-->` nên lời nhắn như "đổi size M -> L" vẫn nguyên vẹn.
_closed_mark = re.compile(_LEAD_IN + _TAG_NAME + _OPTIONAL_COLON + r'(.*?)-{2,3}>`?', _FLAGS)
# Một dấu mở mà không bao giờ đóng: bỏ từ đó tới hết. Hướng dẫn bảo đặt dấu ở cuối, nên phần sau
# chính là lời nhắn cho chủ mà model quên đóng.
_dangling_mark = re.compile(_LEAD_IN + _TAG_NAME + r'.*\Z', _FLAGS)
_mark_prefix = re.compile('^' + _LEAD_IN + _TAG_NAME + _OPTIONAL_COLON, re.I)
_tag_anywhere = re.compile(_TAG_NAME, re.I)
_trailing_closer = re.compile(r'-{1,3}>`?\s*\Z')
_trailing_opener = re.compile(r'<!-{1,3}\s*\Z')
_space_before_newline = re.compile(r'[ \t]+\n')
_many_blank_lines = re.compile(r'\n{3,}')

PROMPT_HINT = f"""
## When a person must step in

Some messages need someone from the business, because you cannot fully handle them on your own: the information is
not in what you were given, only the owner can decide (a special price, a refund, a complaint, a booking), or the
customer asks to talk to a person. Answer the customer anyway, exactly as your instructions say, and then end with ONE
hidden line, placed last:
<!-- {TAG}: <a short note for the owner: who the customer is, what they need, what you have told them so far> -->
Naota takes that line out before the customer sees anything and hands the note to the owner. Leave it out when your
answer settles the message, and do not repeat it on later messages about the same matter.
"""


def _clean_note(fragment) -> str:
    """Bỏ phần đóng còn sót ở cuối, dồn mọi khoảng trắng về một dấu cách, cắt ở NOTE_MAX ký tự."""
    body = str(fragment or '').strip()
    body = _trailing_closer.sub('', body)
    return ' '.join(body.split())[:NOTE_MAX]


def _polish(reply: str) -> str:
    """Dọn câu trả lời sau khi gỡ dấu: `<!--` trơ trọi ở cuối, khoảng trắng cuối dòng, dòng trống thừa."""
    without_opener = _trailing_opener.sub('', reply.rstrip())
    single_spaced = _space_before_newline.sub('\n', without_opener)
    return _many_blank_lines.sub('\n\n', single_spaced).strip()


def _remove_marks(source: str) -> tuple[str, list[str]]:
    """Gỡ dấu đóng đủ trước, rồi tới dấu bỏ dở ở cuối. Trả (phần còn lại, các lời nhắn theo thứ tự)."""
    messages = []
    for hit in _closed_mark.finditer(source):
        messages.append(_clean_note(hit.group(1)))
    remainder = _closed_mark.sub('', source)
    dangling = _dangling_mark.search(remainder)
    if dangling is not None:
        tail = _mark_prefix.sub('', dangling.group(0).strip())
        messages.append(_clean_note(tail))
        remainder = remainder[: dangling.start()]
    return remainder, messages


def pick(text: Any) -> tuple[str, str | None]:
    """Trả (câu trả lời đã gỡ mọi dấu cần người, lời nhắn cho chủ).

    Lời nhắn là None khi không có dấu nào, là "" khi có dấu mà trống. Dấu đúng dạng hay viết lệch
    đều bị gỡ, để khách không bao giờ thấy."""
    source = str(text or '')
    if _tag_anywhere.search(source) is None:
        return source, None
    remainder, messages = _remove_marks(source)
    first_message = ''
    for message in messages:
        if message:
            first_message = message
            break
    return _polish(remainder), first_message
