"""Test lấy model Claude LIVE cho provider anthropic-cli. Chạy tay / CI:

    python tests/run.py claude_models

Không chạm mạng: chỉ kiểm phần suy alias + fallback khi không có API key.

File này KHÔNG còn kiểm phần đọc credential, vì phần đó đã bị gỡ khỏi mã: Naota
không đọc token OAuth của Claude Code nữa (Anthropic cấm dùng token gói
Free/Pro/Max ngoài Claude Code và Claude.ai - xem server/claude_auth.py). Nguồn
duy nhất còn lại cho danh sách live là `anthropic_api_key`. Mục 3 dưới đây là
canary chống hồi quy: hễ có ai đưa lại đường đọc credential vào module này thì
test đỏ.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio, sys


import claude_models as cm  # noqa: E402

_breaks = list()


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


# == 1. Suy alias từ danh sách live ==
identifiers = [
    'claude-opus-5',
    'claude-sonnet-5',
    'claude-fable-5',
    'claude-opus-4-8',
    'claude-haiku-4-5-20251001',
    'claude-opus-4-1-20250805',
]
al_val = cm.aliases(identifiers)
verify('alias gồm đủ các dòng model', al_val == ['opus', 'sonnet', 'fable', 'haiku'])
verify('alias không trùng lặp', len(al_val) == len(set(al_val)))
verify('bỏ qua id lạ', cm.aliases(['gpt-4o', 'claude', 'claude-', 'x-opus-5']) == [])

# == 2. Không có API key → None để caller giữ catalog tĩnh ==
# Đây là đường BÌNH THƯỜNG chứ không phải lỗi: phần đông người dùng chạy bằng
# gói subscription và không có API key. Bốn alias trong config.py vẫn trỏ bản
# mới nhất nên picker vẫn đủ dùng.
verify('không key → None', asyncio.run(cm.fetch_models('')) is None)
verify('key toàn khoảng trắng cũng là không key', asyncio.run(cm.fetch_models('   ')) is None)

# == 3. CANARY: module không được đọc credential của người dùng ==
# Soi bằng TOKEN MÃ chứ không bằng lời văn: tên file credential và chữ "OAuth"
# vẫn còn trong docstring của module (nó kể lại vì sao đường cũ bị gỡ), nên
# canary bắt chữ sẽ đỏ vì chính đoạn giải thích - bắt lời văn thay vì bắt mã.
# Mấy chuỗi dưới đây thì không bao giờ nằm trong một câu tiếng Việt.
_code_text = (SERVER / 'claude_models.py').read_text(encoding='utf-8')
for _cam in (
    'subprocess',
    'read_text(',
    'os.getenv(',
    'Path.home()',
    '"Authorization"',
    'claudeAiOauth',
    'find-generic-password',
):
    verify(f'CANARY: không còn mã đọc credential ({_cam!r})', _cam not in _code_text)
verify('CANARY: không còn hàm oauth_token', not hasattr(cm, 'oauth_token'))
verify(
    'CANARY: module chỉ còn đúng hai hàm công khai',
    sorted(num for num in vars(cm) if not num.startswith('_') and callable(getattr(cm, num)))
    == ['aliases', 'fetch_models'],
)
verify('chỉ xác thực bằng x-api-key', 'x-api-key' in _code_text)

print('')
if _breaks:
    print(f'{len(_breaks)} test HỎNG: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('Tất cả test claude_models đã qua.')
