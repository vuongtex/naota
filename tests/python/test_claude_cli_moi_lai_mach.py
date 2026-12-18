"""Claude Code phải MỒI LẠI từ SQLite ở MỌI ca mạch trống, không riêng ca xoay chủ
động.

    python tests/run.py moi_lai_mach

Lỗi thật (đã được báo): giữa hội thoại, Naota đột nhiên hỏi lại "bạn muốn so
sánh cái gì?" như thể chưa từng nói chuyện. Nguyên nhân: nhánh anthropic-cli chỉ
bootstrap_prompt khi `_cli_xoay_mach` (xoay mạch chủ động vì vượt ngưỡng token),
trong khi mạch còn trống ở BA ca khác:

  1. Đường tắt (fast path) vừa trả lời xong thì dọn liên kết mạch
     (set_cli_session_id(conv_sid, "")) và TIN rằng lượt sau dựng lại từ SQLite
     - comment tại chỗ đó ghi rõ như vậy, nhưng nhánh Claude Code không hề làm.
  2. Lượt trước đứt trước sự kiện `final` nên chưa kịp lưu session id.
  3. Update/restart làm rollout cũ của CLI biến mất.

Codex (9063) và Gemini (8914) đều mồi "khi không có mạch"; Claude Code là nhánh
duy nhất gate theo "vừa xoay". Test này khoá bất biến CẤU TRÚC: điều kiện
bootstrap của nhánh anthropic-cli phải là "mạch trống", để cả ba ca trên cùng
được cứu.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import re
import sys

_fails = []


def check(name, cond, them='') -> None:
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(them) + ']') if them and not cond else '')
    )
    if not cond:
        _fails.append(name)


src = (ROOT / 'server' / 'main.py').read_text(encoding='utf-8')

provider_at = src.find('PROVIDER anthropic-cli')
check('tìm thấy nhánh anthropic-cli', provider_at > 0)
# The region ends where the lane defines its engine call, right after the
# seeding code. It used to be a fixed 6000 characters, then 7000 (skill
# suggestions added three lines), and broke each time a line was added near
# the top of the lane.
consume_at = src.find('async def _consume_claude', provider_at)
check('tìm thấy cuối vùng mồi lại (_consume_claude)', consume_at > provider_at)
vung = src[provider_at:consume_at]

i_gate = vung.find('if not cli.session_id:')
i_boot = vung.find('compaction.bootstrap_prompt')
check(
    'CANARY: bootstrap chạy khi MẠCH TRỐNG (if not cli.session_id), không riêng ca xoay',
    0 < i_gate < i_boot,
)
check(
    'không còn gate bootstrap theo _cli_xoay_mach',
    not re.search(r'if _cli_xoay_mach:\s*\n(\s+#[^\n]*\n)*\s+_cli_raw', vung),
)

check(
    'xoay mạch đặt cli.session_id = None (rơi vào gate mạch trống)',
    'cli.session_id = None' in vung,
)

# 3. Mồi lại phải bỏ message hiện tại ([:-1]) và mang theo tóm tắt nén nếu có.
# the history is read in a worker thread (performance stage 3); [:-1] still
# drops the current message.
check(
    'transcript mồi bỏ message user hiện tại',
    'store.get_messages(conv_sid)[:-1]' in vung
    or '(await asyncio.to_thread(store.get_messages, conv_sid))[:-1]' in vung,
)
check('mang theo compact_summary khi mồi', 'summary=_row0.get("compact_summary")' in vung)

check(
    'Codex vẫn mồi khi không có thread',
    re.search(
        r'_codex_current if stored_codex_thread else\s*\n\s*compaction\.bootstrap_prompt', src
    ),
)
check(
    'Grok vẫn mồi khi không có mạch',
    re.search(r'_k_cur if _k_mach else compaction\.bootstrap_prompt', src),
)

# 5. bootstrap_prompt với phiên MỚI (chưa có lịch sử) phải trả nguyên prompt -
# gate mới chạy cho cả lượt đầu tiên nên ca này thành đường nóng, hỏng là mọi
# phiên mới hỏng.
sys.path.insert(0, str(ROOT / 'server'))
import compaction  # noqa: E402

check(
    'bootstrap_prompt([]) trả nguyên prompt (phiên mới không bị bọc header thừa)',
    compaction.bootstrap_prompt([], 'câu hỏi đầu tiên') == 'câu hỏi đầu tiên',
)
_prompt = compaction.bootstrap_prompt(
    [
        {'role': 'user', 'content': 'giá systeme.io?'},
        {'role': 'assistant', 'content': 'gói unlimited 97 đô một tháng'},
    ],
    'ok tra và so sánh giúp anh nhé',
)
check('mồi lại mang đủ hai vai của lượt cũ', 'giá systeme.io?' in _prompt and '97 đô' in _prompt)
check('yêu cầu hiện tại nằm cuối, nguyên văn', _prompt.endswith('ok tra và so sánh giúp anh nhé'))

print()
if _fails:
    print(f'{len(_fails)} test HỎNG: ' + ', '.join(_fails))
    sys.exit(1)
print('Tất cả test moi_lai_mach đã qua.')
