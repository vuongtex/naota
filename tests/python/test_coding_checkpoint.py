"""Mốc khôi phục tự động và Hoàn tác an toàn của phiên Coding.

    python tests/run.py coding_checkpoint

Bốn lời hứa:
  - Tạo mốc KHÔNG chạm vào repo của người dùng: không đổi index, không thêm commit, ref, tag,
    stash nào vào `.git` của họ. Chạy được cả ở thư mục không phải git.
  - Mỗi lượt tối đa một mốc cho mỗi thư mục.
  - Hoàn tác an toàn trả lại file model đã đụng, GIỮ file người dùng tự sửa sau lần cuối model
    làm việc, và chụp trạng thái hiện tại trước khi trả (hoàn tác được cả lần hoàn tác).
  - Thư mục quá lớn hay là gốc ổ đĩa thì không chụp, và nói lý do thay vì treo."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_scratch = tempfile.mkdtemp(prefix='naota-checkpoint-')
os.environ['NAOTA_STATE_DIR'] = _scratch

import coding_checkpoint as cc  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


if not shutil.which('git'):
    print('bỏ qua: máy không có git')
    print('OK - test_coding_checkpoint: bỏ qua trên máy không có git')
    raise SystemExit(0)


def git_fn(sock2, *params):
    return subprocess.run(
        ['git', '-C', str(sock2)] + list(params), capture_output=True, text=True
    ).stdout


sock = Path(_scratch) / 'du-an'
sock.mkdir()
(sock / 'a.py').write_text('A1\n', encoding='utf-8')
(sock / 'b.py').write_text('B1\n', encoding='utf-8')
(sock / 'node_modules').mkdir()
(sock / 'node_modules' / 'rac.js').write_text('x', encoding='utf-8')
git_fn(sock, 'init', '-q')
git_fn(sock, '-c', 'user.email=a@b', '-c', 'user.name=a', 'add', 'a.py')
git_fn(sock, '-c', 'user.email=a@b', '-c', 'user.name=a', 'commit', '-q', '-m', 'dau')
truoc = (
    git_fn(sock, 'status', '--porcelain'),
    git_fn(sock, 'rev-parse', 'HEAD'),
    git_fn(sock, 'for-each-ref'),
    git_fn(sock, 'stash', 'list'),
    (sock / '.git' / 'index').read_bytes(),
)

# == 1. Tạo mốc, một lần mỗi lượt ==
cc.luot_moi('s')
verify('tạo mốc lần đầu không báo lỗi', cc.tao_neu_can('s', str(sock), 'thử') == '')
cc.tao_neu_can('s', str(sock), 'lần hai cùng lượt')
verify('cùng lượt chỉ một mốc', len(cc.danh_sach('s')) == 1)
sau_val = (
    git_fn(sock, 'status', '--porcelain'),
    git_fn(sock, 'rev-parse', 'HEAD'),
    git_fn(sock, 'for-each-ref'),
    git_fn(sock, 'stash', 'list'),
    (sock / '.git' / 'index').read_bytes(),
)
verify('không chạm vào repo người dùng (status, HEAD, ref, stash, index)', truoc == sau_val)

# == 2. Model sửa, người dùng sửa, rồi hoàn tác an toàn ==
mid = cc.danh_sach('s')[0]['id']
(sock / 'a.py').write_text('A2 model\n', encoding='utf-8')
cc.ghi_nhan_hoat_dong('s', sock / 'a.py')
(sock / 'moi.py').write_text('model tạo\n', encoding='utf-8')
(sock / 'b.py').unlink()
cc.ghi_nhan_hoat_dong('s')
time.sleep(2.2)
(sock / 'nguoi.py').write_text('người dùng tạo\n', encoding='utf-8')
os.utime(sock / 'nguoi.py', (time.time() + 5, time.time() + 5))
tmp_dir = {xval['file']: xval['trang_thai'] for xval in cc.thay_doi('s', mid)['file']}
verify(
    'thấy file sửa, file mới, file xoá',
    tmp_dir.get('a.py') == 'M' and tmp_dir.get('moi.py') == 'A' and tmp_dir.get('b.py') == 'D',
)
verify(
    'không theo dõi node_modules',
    not any(key_name.startswith('node_modules') for key_name in tmp_dir),
)
verify(
    'diff một file',
    '-A1' in cc.diff_file('s', mid, 'a.py') and '+A2 model' in cc.diff_file('s', mid, 'a.py'),
)
kq = cc.khoi_phuc('s', mid)
verify('trả lại file model sửa', (sock / 'a.py').read_text() == 'A1\n')
verify('xoá file model tạo', not (sock / 'moi.py').exists())
verify('khôi phục file bị xoá', (sock / 'b.py').read_text() == 'B1\n')
verify(
    'giữ file người dùng tạo sau lần cuối model làm việc',
    (sock / 'nguoi.py').exists() and 'nguoi.py' in kq['giu_nguyen'],
)
verify('chụp trạng thái trước khi hoàn tác', bool(kq['moc_truoc_khi_hoan_tac']))

# == 3. Hoàn tác cả lần hoàn tác ==
kq2 = cc.khoi_phuc('s', kq['moc_truoc_khi_hoan_tac'], an_toan=False)
verify(
    'hoàn tác lần hoàn tác đưa sửa của model trở lại',
    (sock / 'a.py').read_text() == 'A2 model\n' and (sock / 'moi.py').exists(),
)
kq3 = cc.khoi_phuc('s', mid, chi_file='a.py')
verify(
    'khôi phục đúng một file',
    (sock / 'a.py').read_text() == 'A1\n'
    and (sock / 'moi.py').exists()
    and kq3['da_tra'] == ['a.py'],
)

# == 4. Không phải git vẫn chụp được ==
TM_val = Path(_scratch) / 'thu-muc-thuong'
TM_val.mkdir()
(TM_val / 'x.txt').write_text('1', encoding='utf-8')
cc.luot_moi('s2')
verify(
    'thư mục không phải git vẫn tạo mốc',
    cc.tao_neu_can('s2', str(TM_val)) == '' and len(cc.danh_sach('s2')) == 1,
)

# == 5. Từ chối có lý do ==
cu_val = cc.FILE_TOI_DA_SO
cc.FILE_TOI_DA_SO = 3
for idx in range(5):
    (TM_val / f'f{idx}.txt').write_text(str(idx), encoding='utf-8')
cc.luot_moi('s2')
canh_bao = cc.tao_neu_can('s2', str(TM_val))
verify('thư mục quá nhiều file thì không chụp, nói lý do', 'hơn' in canh_bao and 'file' in canh_bao)
cc.FILE_TOI_DA_SO = cu_val
verify('thư mục home thì không chụp', 'home' in cc._quet(str(Path.home()))[2])
try:
    cc.thay_doi('s', 'khong-co')
    verify('mốc lạ bị từ chối', False)
except cc.LoiMoc:
    verify('mốc lạ bị từ chối', True)
try:
    cc.thay_doi('s2', mid)
    verify('mốc của phiên khác bị từ chối', False)
except cc.LoiMoc:
    verify('mốc của phiên khác bị từ chối', True)

# == 6. Giữ tối đa GIU_MOC mốc mỗi thư mục, xoá phiên thì bỏ hết ==
cu_val = cc.GIU_MOC
cc.GIU_MOC = 3
for idx in range(5):
    cc.luot_moi('s4')
    cc.tao_neu_can('s4', str(TM_val))
verify('chỉ giữ GIU_MOC mốc gần nhất', len(cc.danh_sach('s4')) == 3)
cc.GIU_MOC = cu_val
cc.don_phien('s4')
verify('xoá phiên thì bỏ mọi mốc của nó', cc.danh_sach('s4') == [])

print()
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_coding_checkpoint: tất cả pass')
