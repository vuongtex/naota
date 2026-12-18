"""Câu trả lời trên khung chat web phải ĐỌC ĐƯỢC, không phải một khối văn xuôi.

    python tests/run.py chat_de_doc

Lỗi đã gặp: những câu trả lời dài trên khung chat đổ ra thành hết đoạn văn xuôi
này tới đoạn văn xuôi khác, không gạch đầu dòng, không tiêu đề, không chỗ nào
cho mắt bám. Lý do: trước đây Naota được chỉnh cho dễ đọc thành tiếng (voice),
còn giờ phần lớn là chat, và văn xuôi liền khối render ra rất khó đọc.

Gốc rễ là một luật trong CLAUDE.md có thật: "KHÔNG dùng bảng markdown, dấu gạch
ngang dày, hay header khi báo cáo trong chat. Prose ngắn gọn". Luật đó viết cho
thời dùng bằng giọng nói và nó đúng cho thời đó. Nhưng nó cấm nguyên cả bộ công
cụ trình bày trên một kênh vẽ được đủ markdown, và nút loa của dashboard thì đã
tự bóc markdown trước khi đọc (`dashboard/voice.js::_cleanForTTS`) nên nỗi lo
hỏng giọng đọc không còn cơ sở.

Ba lớp phải cùng đổi, thiếu một lớp là hành vi quay về cũ ở đúng đường đó:
  1. CLAUDE.md - luật gốc nạp vào mọi lượt của mọi engine.
  2. `channel_context.build_channel_block("dashboard")` - khối kênh, đứng CUỐI system prompt
     nên nó là tiếng nói to nhất khi model chọn cách trình bày.
  3. `context_compiler` - đường tiết kiệm token không đi qua CLAUDE.md, chỉ có capsule.

Và một luật ngược chiều, quan trọng ngang phần trên: nới cho web KHÔNG được nới
sang kênh chữ thuần. Telegram và Zalo không vẽ được bảng, terminal thì không
render gì cả. Bốn check cuối canh đúng chỗ đó, vì đây là kiểu hồi quy dễ lọt
nhất khi ai đó đi nới luật trình bày."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import re
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-dedoc-'))

import channel_context  # noqa: E402
import context_compiler  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


_CLAUDE_MD_val = (ROOT / 'CLAUDE.md').read_text(encoding='utf-8')
_speech_JS = (ROOT / 'dashboard' / 'voice.js').read_text(encoding='utf-8')

_net = channel_context.build_channel_block('dashboard', {'session_id': 's1'})
_telegram = channel_context.build_channel_block('telegram', {'chat_id': '42'})
_ZL = channel_context.build_channel_block('zalo', {'chat_id': 'z1'})
_CLI = channel_context.build_channel_block('cli', {'host': 'may-chu'})


# ------------------------------------ 1. CLAUDE.md: luật gốc không còn cấm bộ
# công cụ trình bày ------------------------------------ CANARY: đúng câu cũ.
# Nó là thứ đã sinh ra mấy bức tường chữ ngoài thực tế, nên nó quay lại là
# bệnh quay lại - dù phần còn lại của file có dặn gì đi nữa.
verify(
    'CANARY: câu cấm cũ đã biến khỏi CLAUDE.md',
    'KHÔNG dùng bảng markdown, dấu gạch ngang dày, hay header khi báo cáo trong chat'
    not in _CLAUDE_MD_val,
)

# CLAUDE.md nay là TIẾNG ANH - soi câu tiếng Anh tương đương. Luật thì không đổi.
for tu_val in ('bullets', 'Bold what people scan for', '###', 'Short paragraphs'):
    verify(f"CLAUDE.md dạy dùng '{tu_val}'", tu_val in _CLAUDE_MD_val)
verify(
    'CLAUDE.md nói rõ TTS tự bóc markdown (hết cớ viết xấu vì sợ voice)',
    'TTS' in _CLAUDE_MD_val and 'strips markdown' in _CLAUDE_MD_val,
)
verify(
    'CLAUDE.md vẫn chặn thói bẻ ý nhỏ thành báo cáo', 'Structure serves length' in _CLAUDE_MD_val
)
# Ký ức cũ "không thích bảng markdown" được nạp vào MỌI lượt và sẽ lặng lẽ kéo
# hành vi về cũ nếu luật mới không nói thẳng ai thắng ai.
verify(
    'CLAUDE.md xử lý ký ức cũ về định dạng (luật mới thắng)',
    'memory' in _CLAUDE_MD_val and 'beats that memory' in _CLAUDE_MD_val,
)
verify('luật cấm em dash còn nguyên', 'NEVER use the em dash character' in _CLAUDE_MD_val)
verify('chính CLAUDE.md không chứa em dash', '\u2014' not in _CLAUDE_MD_val)


# ------------------------------------ 2. Cơ sở của luật: TTS thật sự bóc
# markdown trước khi đọc ------------------------------------ Nếu chỗ này hỏng
# thì luật ở trên thành lời hứa suông, và người dùng bật loa lên sẽ nghe
# "thăng thăng thăng doanh thu" thay vì "doanh thu". Lấy phần SAU lần nhắc
# cuối cùng: tên này xuất hiện ở chỗ gọi trước, chỗ định nghĩa sau.
_clean = _speech_JS.split('_cleanForTTS')[-1] if '_cleanForTTS' in _speech_JS else ''
verify('voice.js có bộ lọc _cleanForTTS', bool(_clean))
verify('TTS bóc tiêu đề markdown', '#{1,6}' in _clean)
verify('TTS bóc dấu gạch đầu dòng', '[-*•]' in _clean)
verify('TTS bóc chữ in đậm', '\\*\\*(.+?)\\*\\*' in _clean)
verify('TTS bóc ô bảng markdown', '\\|' in _clean)


# ------------------------------------ 3. Khối kênh dashboard: dạy trình bày,
# vì nó đứng cuối prompt ------------------------------------ The block is
# English since 2026-11-15 (the core prompt is English; people still write any
# language).
verify('khối web có hẳn mục cách trình bày', 'How to lay out answers in this chat' in _net)
verify('web: nói rõ khung chat render đủ markdown', 'renders FULL markdown' in _net)
for tu_val in ('bullets', 'bold', '###', 'tables'):
    verify(f"web: có dạy '{tu_val}'", tu_val in _net.lower() or tu_val in _net)
verify('web: gọi tên đúng cái bệnh (văn xuôi liền mạch)', 'unbroken prose paragraphs' in _net)
verify('web: trấn an chuyện giọng đọc để khỏi tự siết lại', 'strips markdown' in _net)
verify(
    'web: vẫn dặn ngắn gọn, không lấy định dạng làm cớ viết dài',
    'voice of a person speaking' in _net and 'write longer' in _net,
)
verify('khối web không dính em dash', '\u2014' not in _net)


# ------------------------------------ 4. Đường tiết kiệm token (capsule) nói
# cùng một thứ ------------------------------------ Đường này KHÔNG đọc
# CLAUDE.md. Bỏ quên nó thì bật "Siêu tiết kiệm" là văn xuôi quay lại, mà
# người dùng không có cách nào đoán ra vì sao cùng một câu hỏi lại ra hai kiểu
# trình bày.
_hdr_net = context_compiler.ContextCompiler._channel_contract('dashboard')
verify('capsule web: dạy chia đoạn', 'paragraphs of 1-3 sentences' in _hdr_net)
verify('capsule web: dạy gạch đầu dòng', 'bullets' in _hdr_net)
verify('capsule web: cho dùng bảng khi so sánh', 'a table when comparing' in _hdr_net)
_loi = context_compiler.ContextCompiler._output_contract_text('dashboard')
verify("phần 'Cách trả lời' vẫn còn (Core Contract trỏ vào đây)", 'How to answer' in _loi)
verify("phần 'Cách trả lời' nay có luật trình bày", 'bullets' in _loi)
verify('capsule không dính em dash', '\u2014' not in _hdr_net and '\u2014' not in _loi)


# ------------------------------------ 5. Nới cho web KHÔNG được tràn sang
# kênh chữ thuần ------------------------------------
verify('Telegram: vẫn cấm bảng', 'do not use tables' in _telegram)
verify('Zalo: vẫn cấm bảng', 'do not use tables' in _ZL)
verify('CLI: vẫn cấm bảng', 'NEVER use tables' in _CLI)
verify(
    'CLI: vẫn cấm ảnh nhúng và link markdown',
    'do not embed images' in _CLI and 'do not use markdown links' in _CLI,
)
verify(
    'capsule Telegram: vẫn cấm bảng',
    'no Markdown tables' in context_compiler.ContextCompiler._channel_contract('telegram'),
)
verify(
    'capsule CLI: vẫn cấm bảng',
    'NO Markdown tables' in context_compiler.ContextCompiler._channel_contract('cli'),
)
for ten, khoi in (('Telegram', _telegram), ('Zalo', _ZL), ('CLI', _CLI)):
    verify(f'{ten}: vẫn được dùng gạch đầu dòng khi liệt kê', '`- ` bullets' in khoi)
verify(
    'CLI: không dạy dùng ** để in đậm',
    not re.search(r'bold[^.\n]*\*\*', _CLI) and 'do not wrap words in `**`' in _CLI,
)


if _breaks:
    raise SystemExit(f'\nFAIL - test_chat_de_doc: {len(_breaks)} lỗi')
print('\nOK - test_chat_de_doc: tất cả pass')
