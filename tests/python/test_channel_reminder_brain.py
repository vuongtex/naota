"""Test: recipe curl POST /reminders trong channel_context PHẢI mang field
'brain' của phiên.

Đây là bug "chat bằng brain khác (vd My Second Brain) nhưng nhắc hẹn vẫn rơi vào
Brain Default": recipe curl cũ bỏ trống brain, mà endpoint /reminders thiếu
brain thì âm thầm dùng default.

Chạy tay / CI (không cần pytest, không chạm mạng):

    python tests/run.py channel_reminder_brain

Phủ: có brain_root → recipe /reminders (Telegram + dashboard) chứa 'brain' đúng
path và JSON hợp lệ; path có KHOẢNG TRẮNG vẫn là JSON chuỗi hợp lệ; recipe
send-file KHÔNG bị chèn brain; thiếu brain_root → không có field brain (giữ
tương thích) và có ghi chú cảnh báo rơi về Brain Default; có gợi ý dùng tool
naota_schedule."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import json
import os
import re
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-chanbrain-'))

import channel_context as cc  # noqa: E402

_breaks = []
knowledge = '/brains/My Second Brain'  # có KHOẢNG TRẮNG - kiểm JSON quoting


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


def _nudge_json(block_val):
    """Bóc JSON body của curl POST /reminders trong block (thu gọn xuống 1 dòng
    trước). Trả dict đã parse, hoặc None nếu không tìm/không parse được."""
    plain = ' '.join(block_val.split('\n'))
    for blob_val in re.findall(r"-d '(\{.*?\})'", plain):
        if '"delay_min"' in blob_val and '"path"' not in blob_val:
            try:
                return json.loads(blob_val)
            except json.JSONDecodeError:
                return None
    return None


# == Telegram CÓ brain_root ==
telegram2 = cc.build_channel_block(
    'telegram', {'chat_id': '12345'}, telegram_running=True, port=7777, brain_root=knowledge
)
verify(
    'TG: recipe /reminders có field brain đúng path (substring)',
    f'"brain":{json.dumps(knowledge)}' in telegram2,
)
rj_val = _nudge_json(telegram2)
verify('TG: body /reminders là JSON hợp lệ', isinstance(rj_val, dict))
verify('TG: brain trong body = path phiên', (rj_val or {}).get('brain') == knowledge)
verify('TG: vẫn giữ chat_id đúng người', (rj_val or {}).get('chat_id') == '12345')
verify('TG: gợi ý dùng tool naota_schedule', 'naota_schedule' in telegram2)
verify(
    'TG: fallback huỷ dùng đúng POST /reminders/cancel',
    'POST http://127.0.0.1:7777/reminders/cancel' in telegram2,
)
verify(
    'TG: fallback huỷ dùng form-data id + brain',
    '--data-urlencode "id=<r_id>"' in telegram2
    and f'--data-urlencode "brain={knowledge}"' in telegram2,
)
verify(
    'TG: cấm DELETE/JSON và sửa thẳng reminders.json',
    'do NOT call DELETE' in telegram2
    and 'do NOT guess a JSON body' in telegram2
    and 'NEVER edit `Naota/reminders.json` directly' in telegram2,
)
sendfile_blobs = [
    second
    for second in re.findall(r"-d '(\{.*?\})'", ' '.join(telegram2.split('\n')))
    if '"path"' in second
]
verify(
    'TG: recipe send-file KHÔNG chèn brain',
    sendfile_blobs and all('"brain"' not in second for second in sendfile_blobs),
)

# == Telegram KHÔNG brain_root → tương thích cũ, không có brain, có cảnh báo ==
tg0_val = cc.build_channel_block('telegram', {'chat_id': '1'}, telegram_running=True, port=7777)
rj0_val = _nudge_json(tg0_val)
verify(
    'TG không brain_root: body KHÔNG có field brain',
    isinstance(rj0_val, dict) and 'brain' not in rj0_val,
)
verify('TG không brain_root: có ghi chú rơi về Brain Default', 'Brain Default' in tg0_val)

# == Dashboard CÓ brain_root ==
dash_val = cc.build_channel_block(
    'dashboard', telegram_running=True, port=7777, brain_root=knowledge
)
verify(
    'Dashboard: recipe /reminders có brain đúng path',
    f'"brain":{json.dumps(knowledge)}' in dash_val,
)
rjd_val = _nudge_json(dash_val)
verify(
    'Dashboard: body /reminders JSON hợp lệ + brain đúng',
    isinstance(rjd_val, dict) and rjd_val.get('brain') == knowledge,
)

# == Dashboard KHÔNG brain_root → không brain (tương thích) ==
dash0_val = cc.build_channel_block('dashboard', telegram_running=True, port=7777)
rjd0_val = _nudge_json(dash0_val)
verify(
    'Dashboard không brain_root: body KHÔNG có brain',
    isinstance(rjd0_val, dict) and 'brain' not in rjd0_val,
)

print()
if _breaks:
    print('FAILED (%d): %s' % (len(_breaks), ', '.join(_breaks)))
    raise SystemExit(1)
print('ALL PASS')
