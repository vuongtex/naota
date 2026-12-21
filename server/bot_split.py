"""Cho bot gửi một câu trả lời thành vài tin chat ngắn thay vì một khối chữ dài.

Agent tự chọn: muốn tách thì viết một dòng chỉ có `SPLIT_MARK` giữa các tin, kênh gửi mỗi phần
thành một tin riêng. Naota không tự tách theo dòng trống (trong một tin, dòng trống là cách viết
bình thường); chỉ có dấu mới tách.

Bảng `CHANNELS` ghi kênh nào gửi được từng phần riêng (lúc đầu chỉ Zalo cá nhân, nên khách trên
Messenger, Zalo OA và Telegram nhận một khối dài). Ở mọi chỗ khác, như hộp thư, nhật ký bot, bản
nháp cho chủ hay chuỗi bình luận công khai, dấu được đổi thành dòng trống nên khách không bao giờ
thấy nó dưới dạng chữ. Gợi ý trong prompt (`chatbot_runtime.build_bot_prompt`) và bước ghép câu trả
lời (`chatbot_runtime._make_answer_fn`) cùng đọc bảng này, nên hai bên luôn khớp nhau."""

import re
from dataclasses import dataclass
from typing import Any

SPLIT_MARK = '[TACH_TIN]'
# Quá số tin này thì đọc như tin rác: các phần dư được dồn vào tin cuối.
MAX_PARTS = 4
# Khoảng nghỉ (giây) giữa hai tin, để tin tới đúng thứ tự và trông như người thật đang gõ.
PART_PAUSE_S = 1.2

_SPLIT_RE = re.compile(r'\s*\[\s*tach_tin\s*\]\s*', re.I)
_BLANK_LINE = '\n\n'
# Đủ lớn để coi như không giới hạn số phần khi ghép lại thành một tin.
_NO_PART_LIMIT = 10**6


@dataclass(frozen=True)
class ChannelCaps:
    """Đường gửi của một kênh xử lý câu trả lời của bot ra sao.

    `split`: mỗi phần đi thành một tin riêng. `max_len`: số ký tự tối đa một tin chứa được; phần dài
    hơn bị đường gửi cắt ở chỗ hết đoạn, hết dòng hoặc dấu cách (mọi đường gửi lấy giới hạn ở đây).
    `markup`: cách hiện định dạng, "zalo" (đậm, nghiêng, màu), "markdown" (MarkdownV2 của Telegram)
    hoặc "plain" (bỏ hết dấu định dạng)."""

    split: bool
    max_len: int
    markup: str


CHANNELS: dict[str, ChannelCaps] = {
    # Zalo từ chối chữ gần 2000 ký tự; chừa thêm chỗ cho "@Tên" khi tag trong nhóm.
    'zalo_personal': ChannelCaps(split=True, max_len=1500, markup='zalo'),
    # Zalo OA nhận 2000 ký tự một tin.
    'zalo_oa': ChannelCaps(split=True, max_len=1900, markup='plain'),
    # Messenger nhận 2000; chừa phần cho ký tự nhiều byte.
    'messenger': ChannelCaps(split=True, max_len=1900, markup='plain'),
    # Telegram nhận 4096; trừ đi phần ký tự thoát của MarkdownV2.
    'telegram': ChannelCaps(split=True, max_len=3500, markup='markdown'),
}
# Chat id của chuỗi bình luận công khai (Facebook `cmt:`, Instagram `igc:`, xem messenger_bot).
# Ở đó một câu trả lời là đúng một lời đáp dưới bình luận, không bao giờ là một loạt.
COMMENT_PREFIXES = ('cmt:', 'igc:')
# Tên cũ cho nơi gọi có từ trước khi có bảng: các kênh có tách tin.
SPLIT_CHANNELS = tuple(key for key in CHANNELS if CHANNELS[key].split)

PROMPT_HINT = f"""
## Nhắn nhiều tin ngắn

Khách đọc trên điện thoại. Khi câu trả lời có từ hai ý trở lên (ví dụ báo giá rồi gợi ý thêm), bạn được
tách thành nhiều tin ngắn như người thật nhắn: đặt một dòng chỉ có `{SPLIT_MARK}` giữa các tin, tối đa
{MAX_PARTS} tin. Mỗi tin một ý, vài câu. Câu trả lời chỉ có một ý thì gửi một tin, không cần tách.
"""


def splits(channel: Any, chat_id: Any = '') -> bool:
    """Trên kênh này, trong chat này, câu trả lời có được gửi thành nhiều tin không."""
    caps = CHANNELS.get(str(channel or ''))
    if caps and caps.split:
        is_comment_thread = str(chat_id or '').startswith(COMMENT_PREFIXES)
        return not is_comment_thread
    return False


def has_mark(text: Any) -> bool:
    return bool(_SPLIT_RE.search(str(text or '')))


def parts(text: Any, max_parts: int = MAX_PARTS) -> list[str]:
    """Các tin của câu trả lời: bỏ phần trống, nhiều nhất `max_parts` tin, phần dư dồn vào tin cuối."""
    messages = []
    for chunk in _SPLIT_RE.split(str(text or '')):
        chunk = chunk.strip()
        if chunk:
            messages.append(chunk)
    if len(messages) > max_parts:
        last = max_parts - 1
        messages[last:] = [_BLANK_LINE.join(messages[last:])]
    return messages


def joined(text: Any) -> str:
    """Ghép câu trả lời lại thành MỘT tin, mỗi dấu thành một dòng trống. Dùng cho kênh và bản ghi
    không tách tin."""
    if has_mark(text):
        return _BLANK_LINE.join(parts(text, max_parts=_NO_PART_LIMIT))
    return str(text or '')


def outgoing(text: Any, split: bool = True) -> list[str]:
    """Danh sách tin mà đường gửi của bot phát đi cho một câu trả lời.

    Có `split` thì mỗi phần một tin; không thì một tin duy nhất, dấu thành dòng trống (dùng cho
    chuỗi bình luận công khai). Cách nào khách cũng không thấy dấu dưới dạng chữ."""
    message = str(text or '')
    if has_mark(message):
        if split:
            return parts(message) or ['']
        return [joined(message)]
    return [message]
