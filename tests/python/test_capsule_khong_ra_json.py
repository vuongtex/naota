"""Bật tiết kiệm token KHÔNG được biến câu trả lời thành khối JSON.

    python tests/run.py capsule_khong_ra_json

Lỗi đã gặp ở khung chat trên điện thoại, chỗ đáng lẽ là lời chào thì hiện
nguyên:

    {
    "channel": "dashboard",
    "language": "match_user",
    "must_report_missing_evidence": true,
    "no_false_action_claim": true,
    "type": "text",
    "content": "Chào anh Nguyen Van A!"
    }

Nguyên nhân: capsule nhét thẳng object đó vào prompt dưới nhãn `Output contract:
{...}`. Đặt một object JSON ngay trước chỗ model phải trả lời thì model yếu hiểu
là "hãy phát ra object này" - và nó phát thật, kèm luôn câu trả lời nhét vào
trường "content".

Đây là lỗi NẶNG nhất trong ba lỗi từ tấm ảnh đó: hai lỗi kia làm giao diện xấu,
lỗi này làm chính tính năng tiết kiệm token sinh ra rác. Bật lên là hỏng, nên
thà đừng bật.

Object vẫn giữ nguyên trong CompileResult.output_contract cho trace đọc; chỉ
phần ĐƯA CHO MODEL đổi sang lời. Máy đọc dữ liệu, model đọc chữ."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-capsule-'))

import context_compiler as cc  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


_code_text = (ROOT / 'server' / 'context_compiler.py').read_text(encoding='utf-8')

# ------------------------------------ 1. Không còn chỗ nào nhét JSON hợp đồng
# vào prompt ------------------------------------ Ba chỗ dựng system prompt
# đều từng làm việc này. Sót một chỗ là còn một đường sinh ra rác.
verify(
    "CANARY: không còn nhãn 'Output contract: ' kèm JSON trong prompt",
    'Output contract: "' not in _code_text,
)
verify(
    'và không còn json.dumps(output_contract) ở chỗ dựng prompt',
    'json.dumps(output_contract' not in _code_text,
)
verify('có hàm viết hợp đồng thành LỜI', '_output_contract_text' in _code_text)
# Đếm theo tiền tố, không theo cả lời gọi: hàm nay nhận thêm `request.lang`
# (ngôn ngữ trả lời cho đường tiết kiệm token), và sẽ còn nhận thêm tham số
# nữa. Khoá cứng cả chuỗi thì mỗi lần thêm tham số là test đỏ vì một lý do
# chẳng liên quan gì tới thứ nó canh.
verify(
    'cả ba chỗ dựng prompt đều dùng hàm đó',
    _code_text.count('self._output_contract_text(request.channel') >= 3,
)

# ------------------------------------ 2. Lời dặn phải CẤM ĐÍCH DANH việc bọc
# JSON ------------------------------------ Không đủ nếu chỉ "hãy trả lời bằng
# văn xuôi": model vừa nhìn thấy một object thì mặc định của nó là bắt chước.
# Phải nói thẳng là không được bọc.
_loi = cc.ContextCompiler._output_contract_text('dashboard')
verify('cấm đích danh việc bọc trong JSON', 'never wrap the answer' in _loi.casefold())
verify('có nhắc JSON để lời cấm không mơ hồ', 'JSON' in _loi)
verify('cấm in lại chính lời dặn này', 'never repeat these rules' in _loi.casefold())
verify('vẫn giữ luật ngôn ngữ theo người dùng', "Reply in the user's language" in _loi)
verify('vẫn giữ luật thiếu dữ liệu phải nói', 'missing' in _loi.casefold())
verify('vẫn giữ luật không nhận bừa là đã làm xong', 'evidence' in _loi.casefold())
verify('nêu đúng kênh', 'Dashboard' in _loi)
verify(
    'kênh Telegram ra lời riêng', 'Telegram' in cc.ContextCompiler._output_contract_text('telegram')
)
verify('kênh lạ không làm nổ', isinstance(cc.ContextCompiler._output_contract_text(''), str))

for _dau in ('{', '}', '":'):
    verify(f'CANARY: lời dặn không chứa ký tự {_dau!r} của JSON', _dau not in _loi)
verify('KHÔNG dùng em dash', '\u2014' not in _loi)

# ------------------------------------ 3. Object vẫn còn nguyên cho MÁY đọc
# ------------------------------------ Bỏ luôn object là mất dữ liệu trace và
# làm hỏng các chỗ kiểm hợp đồng.
_oc_val = cc.ContextCompiler._output_contract('dashboard')
verify('object hợp đồng vẫn còn', isinstance(_oc_val, dict))
for _key_name in (
    'type',
    'language',
    'channel',
    'must_report_missing_evidence',
    'no_false_action_claim',
):
    verify(f"giữ nguyên trường '{_key_name}'", _key_name in _oc_val)
verify('capsule vẫn mang object ra ngoài', 'output_contract: dict' in _code_text)

# ------------------------------------ 4. Core Contract không được trỏ tới một
# cái tên không còn nữa ------------------------------------ Câu "Trả lời đúng
# output contract" nay trỏ vào hư không vì không còn khối nào tên vậy - model
# đi tìm một thứ không có là mở đường cho nó tự bịa ra.
verify(
    "CANARY: Core Contract không còn trỏ tới 'output contract'",
    'output contract' not in cc.CORE_CONTRACT.casefold(),
)
verify('mà trỏ đúng vào phần Cách trả lời', 'How to answer' in cc.CORE_CONTRACT)
verify('và phần đó có thật trong lời dặn', 'How to answer' in _loi)

print()
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_capsule_khong_ra_json: tất cả pass')
