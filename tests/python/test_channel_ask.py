"""Test hạ khối điều khiển xuống chữ cho kênh không phải web. Chạy tay / CI:

    python tests/run.py channel_ask

KHÔNG mạng. Phủ: NAOTA_ASK xuống danh sách đánh số, NAOTA_METRICS biến mất sạch
(hồi quy cho lỗi rò sang Telegram), JSON hỏng không nuốt câu trả lời."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-asktest-'))

import channel_context  # noqa: E402

_breaks = []


def verify(label2, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label2)
    if not predicate:
        _breaks.append(label2)


strip_val = channel_context.strip_control_blocks

# == 1. NAOTA_ASK xuống danh sách đánh số ==
query_user = (
    'Doanh thu hôm nay 250k.\n\n<!-- NAOTA_ASK: {"question":"Xem kỳ nào?",'
    '"options":[{"label":"Tuần này","desc":"7 ngày"},{"label":"Tháng này"}]} -->'
)
output = strip_val(query_user)
verify('ask: giữ câu trả lời', 'Doanh thu hôm nay 250k.' in output)
verify('ask: có câu hỏi', 'Xem kỳ nào?' in output)
verify('ask: đánh số 1', '1. Tuần này' in output)
verify('ask: đánh số 2', '2. Tháng này' in output)
verify('ask: không lộ khối thô', 'NAOTA_ASK' not in output and '<!--' not in output)

# == 2. NAOTA_METRICS biến mất sạch (hồi quy lỗi rò sang Telegram) ==
met_val = 'Báo cáo xong.\n\n<!-- NAOTA_METRICS: [{"label":"Doanh thu","value":"250k"}] -->'
output = strip_val(met_val)
verify('metrics: biến mất sạch', 'NAOTA_METRICS' not in output and '<!--' not in output)
verify('metrics: giữ câu trả lời', output.strip() == 'Báo cáo xong.')

# == 3. Cả hai khối cùng lúc ==
both_val = (
    'Báo cáo.\n<!-- NAOTA_METRICS: [{"label":"A","value":"1"}] -->\n'
    '<!-- NAOTA_ASK: {"question":"Chọn?","options":[{"label":"a"}]} -->'
)
output = strip_val(both_val)
verify(
    'cả hai: metrics mất, ask thành danh sách',
    'NAOTA_METRICS' not in output and '1. a' in output and 'Chọn?' in output,
)

# == 4. JSON hỏng: bỏ khối rác nhưng KHÔNG nuốt câu trả lời ==
broken = 'Câu trả lời thật.\n<!-- NAOTA_ASK: {"question": hỏng rồi -->'
output = strip_val(broken)
verify('json hỏng: giữ câu trả lời', output.strip() == 'Câu trả lời thật.')
verify('json hỏng: không lộ khối thô', 'NAOTA_ASK' not in output)

# == 5. Thừa lựa chọn cắt còn 4 ==
many_val = (
    '<!-- NAOTA_ASK: {"question":"Chọn?","options":[{"label":"a"},{"label":"b"},'
    '{"label":"c"},{"label":"d"},{"label":"e"}]} -->'
)
output = strip_val(many_val)
verify('thừa lựa chọn: cắt còn 4', '4. d' in output and '5. e' not in output)

# == 6. Không có khối: trả nguyên văn ==
verify('không khối: giữ nguyên', strip_val('Chỉ là câu trả lời.') == 'Chỉ là câu trả lời.')
verify('text rỗng: không nổ', strip_val('') == '')
verify('None: không nổ', strip_val(None) == '')

if _breaks:
    print(f'\nFAIL - {len(_breaks)} test: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_channel_ask: tất cả pass')
