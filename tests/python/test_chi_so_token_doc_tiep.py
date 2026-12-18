"""Chỉ số token phải ĐỌC TIẾP transcript, không parse lại từ đầu mỗi lần.

Bối cảnh (đo trên một máy thật, trang Mức dùng mỗi lần vào đều rất lag):
`~/.claude/projects` có 651 file và 602 MB, file to nhất 25 MB. Bản cũ của
`_scan_claude` thấy size/mtime đổi là `_clear_file` rồi parse LẠI CẢ FILE từ
dòng đầu, trong khi transcript phiên chỉ được GHI THÊM vào cuối. Một phiên
Claude Code đang chạy, mỗi lần ghi thêm một dòng, là cả file bị parse lại. Đo
được: quét đầy đủ mất 27 giây, và trang thì CHỜ quét xong mới vẽ.

File này khoá lại phần khó nhất của cách đọc tiếp - đếm cho ĐÚNG:
  - đọc tiếp phải ra đúng bằng quét lại trọn file, không thiếu và không đếm trùng;
  - dòng cuối chưa ghi xong (chưa có \\n) không được tính, và khi nó ghi xong thì tính ĐÚNG MỘT LẦN;
  - file teo lại (log bị dọn/xoay vòng) thì quét lại trọn, không cộng nhầm lên số cũ.

Chạy:
    python tests/run.py chi_so_token_doc_tiep"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path
import json
import os
import sys
import tempfile
from pathlib import Path

_scratch = Path(tempfile.mkdtemp(prefix='naota-token-index-'))
os.environ['NAOTA_STATE_DIR'] = str(_scratch / 'state')
(_scratch / 'state').mkdir(parents=True, exist_ok=True)

import usage_index as ui  # noqa: E402

breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        breaks.append(label)


journal_folder_path = _scratch / 'projects'
journal_folder_path.mkdir(parents=True, exist_ok=True)
journal = journal_folder_path / 'phien-thu.jsonl'
ui.DB_PATH = _scratch / 'usage_index.db'
ui._claude_dir = lambda: str(journal_folder_path)


def dong_fn(incoming, output2, ts='2026-09-21T08:00:00.000Z'):
    return json.dumps(
        {
            'type': 'assistant',
            'sessionId': 's1',
            'cwd': '/x/brain-thu',
            'timestamp': ts,
            'entrypoint': 'sdk-cli',
            'message': {
                'model': 'claude-opus-5',
                'usage': {'input_tokens': incoming, 'output_tokens': output2},
            },
        },
        ensure_ascii=False,
    )


def ghi_fn(rows, variant='a') -> None:
    with open(journal, variant, encoding='utf-8', newline='\n') as handle:
        for ln_val in rows:
            handle.write(ln_val + '\n')
    # mtime của hệ tệp Windows thô hơn một lượt ghi, mà `_scan_claude` so cả
    # size nên vẫn thấy file đổi; đẩy mtime lên cho chắc, không thì test thành
    # ra phụ thuộc đồng hồ.
    st_val = os.stat(journal)
    os.utime(journal, (st_val.st_atime, st_val.st_mtime + 10))


def ghi_tho_fn(text_val) -> None:
    """Ghi thẳng, KHÔNG thêm xuống dòng - dựng cảnh dòng cuối đang ghi dở."""
    with open(journal, 'a', encoding='utf-8', newline='\n') as handle:
        handle.write(text_val)
    st_val = os.stat(journal)
    os.utime(journal, (st_val.st_atime, st_val.st_mtime + 10))


def quet_fn():
    link = ui._connect()
    try:
        num = ui._scan_claude(link, set(), {})
        link.commit()
        return num
    finally:
        link.close()


def tong_fn():
    link = ui._connect()
    try:
        ret = link.execute(
            'SELECT COALESCE(SUM(input),0), COALESCE(SUM(output),0), '
            'COALESCE(SUM(turns),0) FROM file_daily'
        ).fetchone()
        return tuple(ret)
    finally:
        link.close()


def offset_da_ghi_fn():
    link = ui._connect()
    try:
        ret = link.execute('SELECT offset FROM files_seen WHERE path=?', (str(journal),)).fetchone()
        return (ret[0] or 0) if ret else 0
    finally:
        link.close()


ghi_fn([dong_fn(100, 10), dong_fn(200, 20)], variant='w')
verify('quét lần đầu có đọc file', quet_fn() == 1)
verify('cộng đúng token lần đầu', tong_fn() == (300, 30, 2))
verify('có ghi lại offset để lần sau đọc tiếp', offset_da_ghi_fn() == os.path.getsize(journal))

verify('file không đổi -> bỏ qua, không đọc lại', quet_fn() == 0)
verify('và số liệu giữ nguyên', tong_fn() == (300, 30, 2))

ghi_fn([dong_fn(1, 2)])
verify('ghi thêm thì có quét', quet_fn() == 1)
verify('đọc tiếp cộng đúng phần mới, không đếm trùng phần cũ', tong_fn() == (301, 32, 3))

# ── 4. Dòng cuối không có \n: tính ngay, và KHÔNG được tính lần hai
# ────────── Đây là chỗ dễ sai nhất. Bỏ qua dòng cụt thì một phiên kết thúc mà
# không có xuống dòng bị mất lượt cuối vĩnh viễn; tính nó rồi vẫn đọc tiếp thì
# khi nó được ghi nốt, nó bị đếm hai lần.
ghi_tho_fn(dong_fn(50, 5))  # thiếu \n ở cuối
verify('file dài ra thì có quét', quet_fn() == 1)
verify('dòng cuối không có xuống dòng vẫn được tính', tong_fn() == (351, 37, 4))
verify('nhưng offset dừng TRƯỚC dòng đó', offset_da_ghi_fn() < os.path.getsize(journal))
ghi_tho_fn('\n')  # dòng đó vừa ghi xong
quet_fn()
verify('ghi nốt xuống dòng KHÔNG làm nó bị đếm lần hai', tong_fn() == (351, 37, 4))
ghi_fn([dong_fn(2, 1)])  # rồi ghi thêm một dòng trọn vẹn nữa
quet_fn()
verify('và dòng trọn vẹn tiếp theo vẫn cộng đúng', tong_fn() == (353, 38, 5))

mong_doi_val = tong_fn()
link = ui._connect()
link.execute('DELETE FROM files_seen')
link.execute('DELETE FROM file_daily')
link.execute('DELETE FROM file_hourly')
link.commit()
link.close()
quet_fn()
verify(
    f'quét lại trọn file ra đúng bằng đường đọc tiếp ({mong_doi_val})', tong_fn() == mong_doi_val
)

ghi_fn([dong_fn(7, 3)], variant='w')  # ghi đè, file ngắn hẳn lại
verify('file teo lại thì có quét', quet_fn() == 1)
verify('và đếm lại từ đầu chứ không cộng lên số cũ', tong_fn() == (7, 3, 1))

print('')
print(('ĐỎ: ' + ', '.join(breaks)) if breaks else 'OK - test_chi_so_token_doc_tiep: tất cả pass')
raise SystemExit(1 if breaks else 0)
