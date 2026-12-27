"""Every sentence a customer or the shop owner can read, in one table.

Words only the AI reads are not here. The project owner may replace any sentence: keep the
key and the {places}. Code never depends on what a sentence says.
"""
import re

def _vi(text):
    """A sentence the bot says in Vietnamese whatever language the owner's screens use."""
    return text, text


WORDS = {
    # The commands a customer can type
    'menu_help': _vi(
        'Bot này giúp được gì'
    ),
    'menu_person': _vi(
        'Nhờ người thật hỗ trợ'
    ),
    'menu_id': _vi(
        'Xem ID cuộc trò chuyện này'
    ),
    'hello': _vi(
        'Chào anh chị, em là {name}. Anh chị cứ hỏi, em trả lời trong phạm vi em biết ạ.'
    ),
    'no_name': _vi(
        'trợ lý'
    ),
    'other_command': _vi(
        'Anh chị cứ nhắn câu hỏi bình thường giúp em ạ.'
    ),
    'person_told': _vi(
        'Em đã báo người phụ trách rồi ạ. Trong lúc chờ, anh chị cứ hỏi tiếp ở đây, em hỗ trợ '
        'được tới đâu em hỗ trợ tới đó.'
    ),
    'person_not_told': _vi(
        'Hiện em chưa nối máy sang người trực được ạ. Anh chị cứ hỏi tiếp ở đây, em trả lời được '
        'tới đâu em hỗ trợ tới đó.'
    ),
    'person_reason': _vi(
        'Người hỏi chủ động xin gặp người thật.'
    ),

    # Groups
    'group_not_enabled': _vi(
        'Em chưa được bật cho nhóm này ạ. Chủ bot mở trang Chatbot của Naota, ở thẻ của em sẽ '
        'thấy nhóm này đang chờ, bấm **Cho phép** một cái là em trả lời được ngay.'
    ),
    'chat_id': _vi(
        'ID cuộc trò chuyện này: `{chat}`'
    ),
    'group_open': _vi(
        'Nhóm này **đã được bật** cho em rồi ạ.'
    ),
    'group_closed': _vi(
        'Nhóm này **chưa được bật** cho em. Chủ bot mở trang Chatbot của Naota, thẻ của em sẽ '
        'thấy nhóm này đang chờ, bấm **Cho phép** một cái là xong.'
    ),
    'no_identity': _vi(
        '⚠ Em chưa hỏi được danh tính của chính mình từ Telegram, nên em **không nhận ra khi có '
        'người gọi tên em**. Chủ bot vào trang Chatbot tắt rồi bật lại em giúp ạ.'
    ),
    'privacy_on': _vi(
        'Chế độ riêng tư của Telegram đang **BẬT** cho em. Trong nhóm, thứ chắc chắn tới được em '
        'là **lệnh `/...`** và **tin trả lời thẳng vào tin của em**. Tag tên mà em im thì gần '
        'như luôn là vì cái này.'
    ),
    'privacy_fix': _vi(
        'Sửa bằng MỘT trong hai cách: mở **@BotFather** gõ `/setprivacy`, chọn em, chọn '
        '**Disable**, rồi **xoá em khỏi nhóm và thêm lại** (Telegram chỉ áp chế độ mới khi em '
        'vào lại nhóm); hoặc cho em làm **quản trị viên** nhóm này. Xong thì tắt bật lại em ở '
        'trang Chatbot.'
    ),

    # Bells for the owner
    'bell': (
        'Bot {bot} cần người thật: {who}\n\n{reason}\n\nMở trang Chatbot, thẻ Xem hội thoại để đọc và '
        'trả lời tay.',
        'Bot {bot} needs a human: {who}\n\n{reason}\n\nOpen the Chatbot page, Bot inbox tab, to read '
        'and reply by hand.',
    ),
    "someone": ("khách", "a customer"),
    'need_default': (
        'Bot cần người vào giúp. Tin gần nhất: {latest}',
        'The bot asked for a person. Latest message: {latest}',
    ),
    'stuck': (
        'Bot bí {count} câu liên tiếp. Câu gần nhất: {latest}',
        'The bot was stuck on {count} messages in a row. Latest: {latest}',
    ),
    'hard_one': (
        'Bot không tự trả lời tin này mà để bạn trả lời.\nKhách nhắn: {asked}{note}',
        'The bot did not answer this message itself and left it to you.\nCustomer wrote: '
        '{asked}{note}',
    ),
    'hard_more': (
        'Khách nhắn thêm {count} tin bot để bạn trả lời.\nTin mới nhất: {asked}{note}',
        'The customer sent {count} more messages the bot left to you.\nLatest: {asked}{note}',
    ),
    'hard_note': (
        '\nBot ghi chú: {note}',
        "\nBot's note: {note}",
    ),
    'broken': (
        'Bot {bot} đang lỗi, chưa trả lời được {who}{where}\n\nLỗi: {error}\n\n{nothing}{fix}Mở '
        'trang Chatbot để trả lời tay hoặc xem nhật ký bot. Các lượt hỏng tiếp theo không báo '
        'lại cho tới khi bot chạy được.',
        'Bot {bot} is failing and could not answer {who}{where}\n\nError: {error}\n\n'
        '{nothing}{fix}Open the Chatbot page to reply by hand or read the bot log. Further '
        'failures are not reported again until the bot works.',
    ),
    "broken_where": (" trong nhóm {group}", " in the group {group}"),
    'broken_nothing': (
        'Khách không nhận được tin nào. ',
        'The customer received nothing. ',
    ),
    'broken_fix_login': (
        'Model của bot mất đăng nhập: vào trang Models đăng nhập lại. ',
        "The bot's model lost its sign-in: sign in again on the Models page. ",
    ),
    'broken_fix_quota': (
        'Model của bot đã hết lượt: chờ có lượt lại, hoặc chọn model khác cho bot. ',
        "The bot's model has used up its limit: wait for it to reset, or pick another model for the bot. ",
    ),
    'broken_fix_model': (
        'Model của bot không dùng được nữa: chọn model khác cho bot. ',
        "The bot's model is no longer available: pick another model for the bot. ",
    ),
    'price_held': (
        'Bot định báo giá {amounts}{who} nhưng không thấy số này trong tài liệu, công cụ hay tin '
        'nhắn trước. Câu trả lời đang chờ bạn duyệt trong Hộp thư.',
        'The bot was about to quote {amounts}{who} but this number is not in its documents, '
        'tools or earlier messages. The reply is waiting for your approval in the Inbox.',
    ),
    "price_who": (" cho {name}", " to {name}"),

    # The turn log, when the customer received no words
    'log_left': _vi(
        '(bot im và báo chủ)'
    ),
    'log_left_note': _vi(
        '(bot im và báo chủ: {note})'
    ),
    'log_silent': _vi(
        '(bot chọn không trả lời)'
    ),
    'log_private': _vi(
        '(private reply only) {text}'
    ),
    'log_reacted': _vi(
        '(bot chỉ thả cảm xúc {emoji})'
    ),
    'log_taken': (
        '(bỏ câu trả lời: người trực nhận cuộc chat trong lúc bot chờ gửi)',
        '(reply dropped: a person took the chat before the bot could send)',
    ),
    'log_typed_more': _vi(
        '(bỏ câu trả lời vì khách nhắn thêm trong lúc soạn)'
    ),
    'log_broken': _vi(
        '(lượt hỏng, bot không gửi gì cho khách)'
    ),
    'log_broken_auto': _vi(
        '(lượt Tự đánh giá hỏng, bot không gửi gì)'
    ),
    'log_skipped': _vi(
        '(bot bỏ qua: {reason})'
    ),

    # Errors and warnings
    'leak': (
        'Câu trả lời của bot có đường dẫn thư mục trên máy chủ ({folder}). Naota đã giữ lại, '
        'không gửi cho khách.',
        "The bot's answer named a folder on the server ({folder}). Naota held it back; the "
        'customer got nothing.',
    ),
    "empty_reply": ("AI trả về câu trống.", "The AI returned an empty reply."),
    'already_sent': (
        'Phần đã tới khách qua công cụ trong lượt này không được gửi lại lần hai:',
        'What already reached the customer through a tool during this turn was not sent a second '
        'time:',
    ),

    # Turning a bot on
    'no_bot': (
        'Không có bot nào id đó',
        'No bot with that id',
    ),
    'not_ready': (
        'Bộ giám sát chưa được nối vào server',
        'The supervisor is not wired into the server yet',
    ),
    'no_key': (
        'Chưa có token {channel} cho bot này',
        'This bot has no {channel} token yet',
    ),
    'owner_key': (
        'Token {channel} này đang là bot của Kênh Admin, bot chuyên trách không dùng chung được. '
        'Tạo một bot riêng, hoặc gọi trợ lý ngay trong chat admin bằng /agent <tên>.',
        "This {channel} token is the Admin channel's bot, a dedicated bot cannot share it. "
        'Create a separate bot, or call a partner in the admin chat with /agent <name>.',
    ),
    'no_connector': (
        "Kênh '{channel}' chưa có lớp vận chuyển nào",
        "Channel '{channel}' has no transport yet",
    ),
    'start_failed': (
        'Không khởi động được tài khoản {channel}',
        'Could not start the {channel} account',
    ),
    "key_in_use": ("Khoá này đang do một bot hay tài khoản khác dùng. Mỗi khoá chỉ chạy được ở một chỗ.",
                   "Another bot or account already uses this key. One key can only run in one place."),
    "old_not_stopped": ("Kết nối cũ chưa dừng hẳn. Tắt bot rồi bật lại.", "The old connection has not stopped. Turn the bot off and on again."),

    # Messages of the shop's staff. The end of a file line is a contract: "đã tải về: <path>]".
    "staff_name": ("Nhân viên", "Staff"),
    'staff_image': (
        '[Nhân viên gửi ảnh qua {app}, đã tải về: {path}]',
        '[Staff sent an image on {app}, downloaded to: {path}]',
    ),
    'staff_file': (
        '[Nhân viên gửi file qua {app}, đã tải về: {path}]',
        '[Staff sent a file on {app}, downloaded to: {path}]',
    ),
}
_PLACE = re.compile(r"\{(\w+)\}")


def say(key, pick, /, **fields):
    """The sentence of a key, filled in. Filled in one pass, so braces inside a value stay plain text."""
    return _PLACE.sub(lambda m: str(fields.get(m[1], m[0])), pick(*WORDS[key]))
