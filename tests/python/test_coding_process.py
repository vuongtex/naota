"""Tiến trình nền của terminal engine API: bật, xem, chờ, dừng, dọn.

    python tests/run.py coding_process

Dev server và lệnh build dài không thể chạy tiền cảnh trong một lượt chat. Phải
giữ:
  - Dừng là dừng CẢ NHÓM (dev server hay đẻ tiến trình con; giết mỗi cha là để con mồ côi).
  - Có trần số tiến trình mỗi phiên.
  - Xoá phiên thì mọi tiến trình nền của nó chết theo, thư mục trạng thái bị dọn.
  - Phiên này không thấy, không dừng được tiến trình của phiên khác."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
import time
from pathlib import Path

_scratch = tempfile.mkdtemp(prefix='naota-process-')
os.environ['NAOTA_STATE_DIR'] = _scratch

import coding_terminal as ct  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


def ma_fn(ra_val):
    return next(
        word
        for word in ra_val.replace(',', ' ').replace('(', ' ').split()
        if word.startswith('proc_')
    )


def song_fn(proc_id):
    try:
        os.kill(proc_id, 0)
        return True
    except OSError:
        return False


if os.name == 'nt' or not ct._git_bash():
    print('bỏ qua: tiến trình nền thật cần bash (Windows CI)')
    print('OK - test_coding_process: bỏ qua trên máy không có bash')
    raise SystemExit(0)

sock = Path(_scratch) / 'du-an'
sock.mkdir(parents=True)
G_val = [str(sock.resolve())]

# == 1. Bật, chờ, đọc log ==
ra_val = ct.chay_nen('for i in 1 2 3; do echo nhip $i; sleep 0.2; done', 's1', G_val)
verify('bật nền trả mã proc_', 'proc_' in ra_val and 'naota_process' in ra_val)
p1_val = ma_fn(ra_val)
ra_val = ct.quan_ly('wait', 's1', p1_val, timeout=10)
verify('wait chờ tới khi xong, kèm mã thoát', 'đã xong (exit=0)' in ra_val and 'nhip 3' in ra_val)
ra_val = ct.quan_ly('log', 's1', p1_val, limit=2)
verify('log lấy N dòng cuối', 'nhip 3' in ra_val and 'nhip 1' not in ra_val)
ra_val = ct.quan_ly('log', 's1', p1_val, offset=1, limit=1)
verify('log theo offset', 'nhip 2' in ra_val and 'nhip 3' not in ra_val)
verify('nhận tiền tố duy nhất của mã', 'đã xong' in ct.quan_ly('poll', 's1', p1_val[:10]))

# == 2. Dừng cả nhóm ==
ra_val = ct.chay_nen('sleep 300 & sleep 300 & wait', 's1', G_val)
p2_val = ma_fn(ra_val)
time.sleep(0.5)
tt_val = ct._NEN[p2_val]
nhom_val = tt_val.p.pid
ra_val = ct.quan_ly('kill', 's1', p2_val)
verify('kill báo đã dừng', ra_val.startswith('Đã dừng'))
time.sleep(0.5)


def thanh_vien_song_fn(pgid_val):
    """Tiến trình còn CHẠY trong nhóm (bỏ qua zombie: trong container, init
    không phải lúc nào cũng gặt con mồ côi, nhưng zombie là đã chết). Dùng
    /proc; máy không có /proc thì None."""
    if not Path('/proc').is_dir():
        return None
    ra_val = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            st = (entry / 'stat').read_text()
        except OSError:
            continue
        sau = st[st.rindex(')') + 2 :].split()
        if int(sau[2]) == pgid_val and sau[0] != 'Z':
            ra_val.append(int(entry.name))
    return ra_val


_con_val = thanh_vien_song_fn(nhom_val)
verify('kill giết cả nhóm, không để con mồ côi', _con_val is None or _con_val == [])

# == 3. Cách ly giữa phiên ==
ra_val = ct.chay_nen('sleep 300', 's2', G_val)
p3_val = ma_fn(ra_val)
verify('phiên khác không thấy tiến trình', p3_val not in ct.quan_ly('list', 's1'))
verify('phiên khác không dừng được', ct.quan_ly('kill', 's1', p3_val).startswith('ERROR'))
verify('action sai thì nói rõ', ct.quan_ly('abc', 's2', p3_val).startswith('ERROR'))

# == 4. Trần mỗi phiên ==
cu_val = ct.NEN_MOI_PHIEN
ct.NEN_MOI_PHIEN = 2
ct.chay_nen('sleep 300', 's3', G_val)
ct.chay_nen('sleep 300', 's3', G_val)
verify(
    'quá trần tiến trình mỗi phiên thì từ chối',
    ct.chay_nen('sleep 300', 's3', G_val).startswith('ERROR'),
)
ct.NEN_MOI_PHIEN = cu_val
verify(
    'rào cứng cũng áp cho chạy nền', ct.chay_nen('sudo sleep 1', 's3', G_val).startswith('ERROR')
)

# == 5. Xoá phiên thì dọn ==
pids = [val.p.pid for val in ct._NEN.values() if val.sid in ('s2', 's3')]
ct.don_phien('s2')
ct.don_phien('s3')
time.sleep(0.5)
verify('xoá phiên: mọi tiến trình nền của phiên chết theo', not any(song_fn(pth) for pth in pids))
verify('xoá phiên: thư mục trạng thái bị dọn', not (ct.THU_MUC / 's2').exists())
verify(
    'xoá phiên: không còn trong sổ', not any(val.sid in ('s2', 's3') for val in ct._NEN.values())
)

print()
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_coding_process: tất cả pass')
