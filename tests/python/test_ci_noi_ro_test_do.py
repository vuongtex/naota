"""CI phải NÓI RÕ test nào đỏ, và phép đo thời gian không được đo tốc độ máy.

    python tests/run.py ci_noi_ro_test_do      (KHÔNG mạng)

Hai bài học từ vụ, cùng một lần CI đỏ.

**Một: log không nói được test nào đỏ.** CI không chạy `tests/run.py` (thứ có
sẵn phần tổng kết ở cuối) mà chạy một vòng lặp bash riêng, in tên file TRƯỚC khi
chạy rồi đi tiếp qua chỗ đỏ. Nên tên test đỏ nằm lẫn giữa hàng nghìn dòng ở GIỮA
log, còn phần đuôi - thứ duy nhất đọc được khi log bị cắt - lại là test cuối
cùng, luôn xanh. Kết quả: biết CI đỏ mà không biết đỏ ở đâu, phải tải nguyên log
về mới lần ra. Nay vòng lặp gom tên lại in ở CUỐI và đẩy lên phần tóm tắt của
GitHub.

**Hai: mấy phép đo thời gian đang đo TỐC ĐỘ MÁY.** Cùng một commit chạy hai lần
song song: run `push` xanh, run `pull_request` đỏ. Bước test Python của run đỏ
mất 4 phút, run xanh mất 3 phút - máy chạy hôm đó chậm hơn hẳn. Những ngưỡng
chép tay kiểu `< 0.05` hay `< 0.3` giây không tách được "mã sai" với "máy chậm",
nên chúng đỏ oan và làm mòn niềm tin vào CI, thứ đắt hơn nhiều so với cái chúng
canh.

Cách sửa đã áp dụng, và cũng là luật cho người viết test sau: **suy ngưỡng ra từ
chính hằng số mà phép đo đang canh** (thời gian giả lập CLI chậm, ân hạn kill,
thời gian một nguồn treo), hoặc **so với một phép đo nền lấy ngay trên máy đó**.
Đừng chép tay một con số mili giây. File `test_khoi_dong_nhe.py` once measured a
RATIO against `import fastapi`, now it drops the clock altogether and lists the
outside packages `import main` loads, which is better still when the goal allows
it.

Test này ghim cả hai, vì cả hai đều là loại rất dễ bị lặng lẽ rút gọn lại lúc
dọn code.
"""

from _paths import ROOT  # noqa: E402,F401
import re

CI_val = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
TESTS_val = ROOT / 'tests' / 'python'

_breaks = list()


def verify(ten_val, dieu_kien_val, add='') -> None:
    print(
        ('ok   ' if dieu_kien_val else 'FAIL ')
        + ten_val
        + (('  [' + str(add) + ']') if add and not dieu_kien_val else '')
    )
    if not dieu_kien_val:
        _breaks.append(ten_val)


def _doc_fn(ten_val):
    return (TESTS_val / ten_val).read_text(encoding='utf-8')


# ------------------------------------ 1. CI gom tên test đỏ rồi in ở CUỐI
# ------------------------------------ Cả hai bước (JS và Python) đều phải có,
# không chỉ một: lần đỏ rơi vào bước Python, nhưng bước JS có đúng cùng hình
# dạng vòng lặp nên cùng một khe hở. Bước Python chạy qua tests/run.py (chia 2
# máy, 4 file cùng lúc), nên bốn tính chất dưới đây được ghim ở run.py thay vì
# ở vòng lặp bash; bước JS vẫn là vòng lặp bash.
for nhan_val, lenh_val in (('JS', 'node'),):
    khoi_val = re.search(r'- name: Chạy test ' + nhan_val + r'[\s\S]*?exit \$status', CI_val)
    khoi_val = khoi_val.group(0) if khoi_val else ''
    verify(
        f'bước test {nhan_val}: có gom tên file đỏ lại',
        'dsdo="$dsdo $(basename "$f")"' in khoi_val,
        khoi_val[:120],
    )
    verify(
        f'bước test {nhan_val}: in danh sách đỏ ở CUỐI bước',
        f'echo "ĐỎ (test {nhan_val}):$dsdo"' in khoi_val,
    )
    verify(
        f'bước test {nhan_val}: đẩy luôn lên tóm tắt của GitHub (thấy ngay trên trang Actions)',
        '$GITHUB_STEP_SUMMARY' in khoi_val,
    )
    verify(f'bước test {nhan_val}: vẫn thoát với mã lỗi', 'exit $status' in khoi_val)
    verify(
        f'bước test {nhan_val}: vẫn chạy hết mọi file chứ không dừng ở file đỏ đầu tiên',
        'status=1' in khoi_val and 'break' not in khoi_val,
    )

execute = (ROOT / 'tests' / 'run.py').read_text(encoding='utf-8')
_buoc_py_val = re.search(r'- name: Chạy test Python[\s\S]*?run: (.*)', CI_val)
_lenh_py_val = _buoc_py_val.group(1) if _buoc_py_val else ''
verify(
    'bước test Python: chạy qua tests/run.py, có chia nhóm',
    'tests/run.py' in _lenh_py_val and '--shard' in _lenh_py_val,
    _lenh_py_val,
)
verify('bước test Python: không có ống nào nuốt mã thoát', '|' not in _lenh_py_val, _lenh_py_val)
verify('run.py: gom tên file đỏ lại', 'do.append(ten)' in execute)
verify('run.py: in danh sách đỏ ở CUỐI', 'ra("ĐỎ: " + ", ".join(do))' in execute)
verify(
    'run.py: đẩy tên file đỏ lên tóm tắt của GitHub',
    'GITHUB_STEP_SUMMARY' in execute and '- ĐỎ `{t}`' in execute,
)
verify(
    'run.py: vẫn thoát với mã lỗi khi có file đỏ',
    re.search(r'if do:[\s\S]{0,200}?return 1', execute) is not None,
)
verify(
    'run.py: vẫn chạy hết mọi file chứ không dừng ở file đỏ đầu tiên',
    'break' not in execute.split('def main', 1)[1],
)

# Job tổng hợp `test` (quy tắc bảo vệ nhánh đòi đúng tên này). Thiếu `if:
# always()` thì job phụ thuộc đỏ làm nó bị bỏ qua, và GitHub coi check bị bỏ
# qua là ĐẠT: PR có test đỏ vẫn merge được.
_tong_val = re.search(r'\n  test:\n([\s\S]*?)(?=\n  [\w-]+:\n)', CI_val)
_tong_val = _tong_val.group(1) if _tong_val else ''
verify('CANARY: job tổng hợp `test` còn tồn tại', bool(_tong_val))
verify(
    'CANARY: job `test` phụ thuộc mọi nhóm test',
    'python' in _tong_val and 'chung' in _tong_val,
    _tong_val[:80],
)
verify(
    'CANARY: job `test` có `if: always()`',
    re.search(r'^\s*if: always\(\)\s*$', _tong_val, re.M) is not None,
)
verify(
    'CANARY: job `test` chỉ xanh khi mọi job ra `success`',
    '"$KQ_PYTHON" = "success"' in _tong_val
    and '"$KQ_CHUNG" = "success"' in _tong_val
    and 'exit 1' in _tong_val,
)

# `do` là TỪ KHOÁ của bash. Đặt tên biến là `do` thì tuỳ chỗ mà shell hiểu
# khác nhau, và lỗi kiểu đó chỉ lộ ra lúc CI chạy thật chứ không lộ lúc đọc
# file.
verify(
    'CANARY: không dùng `do` làm tên biến (từ khoá của bash)',
    not re.search(r'^\s*do=', CI_val, re.M),
)

verify(
    'lý do vì sao phải in ở cuối được ghi ngay trong file', 'phần đuôi' in CI_val or 'cắt' in CI_val
)


# ------------------------------------ 2. Phép đo thời gian buộc vào hằng số,
# không chép tay mili giây ------------------------------------ Mỗi mục dưới
# đây là một chỗ ĐÃ từng chép tay một con số và đã được sửa. Ghim lại đúng cái
# tên hằng số, vì bản sửa rất dễ bị "dọn" ngược về một con số cho gọn mắt.
_neo_val = [
    (
        'test_khoi_dong_cham.py',
        ['CHAM_S', 'TUAN_TU_S', 'TRAN_S', 'TREO_S'],
        [r'mat *< *1\.0', r'mat2 *< *1\.5'],
        'trần suy từ số nguồn và thời gian mỗi nguồn',
    ),
    (
        'test_settings_khong_treo_theo_cli.py',
        ['CLI_CHAM_S'],
        [r'mat *< *0\.3'],
        'trần suy từ chính thời gian CLI giả lập',
    ),
    (
        'test_dua_token_claude.py',
        ['_nen'],
        [r'time\.time\(\) *- *t0 *< *0\.05'],
        'so với phép đo nền trên chính máy đó',
    ),
    (
        'test_terminal.py',
        ['TRAN_NGAY_S'],
        [r'tre *< *0\.5'],
        "một trần chung cho mọi phép đo 'trả về ngay'",
    ),
    (
        'test_claude_khong_tu_dang_xuat.py',
        ['AN_HAN_S'],
        [r'< *2\.5'],
        'trần buộc vào ân hạn thật của _kill_tree',
    ),
]
for ten_val, phai_co_val, khong_duoc_val, yval in _neo_val:
    code_text = _doc_fn(ten_val)
    for hang_val in phai_co_val:
        verify(f'{ten_val}: còn dùng {hang_val} ({yval})', hang_val in code_text)
    for xau_val in khong_duoc_val:
        verify(
            f'CANARY: {ten_val} không quay lại ngưỡng chép tay /{xau_val}/',
            re.search(xau_val, code_text) is None,
        )

# Ngưỡng cực hẹp là dấu hiệu chắc chắn của phép đo tốc độ máy: không có lỗi
# thật nào chỉ lộ ra ở mốc dưới 200ms mà không lộ ra ở mốc rộng hơn, trong khi
# một nhịp GC hay một lần đổi tiến trình trên máy chạy CI đã đủ vượt qua nó.
_HEP_val = re.compile(r'(?:time\.time\(\)|perf_counter\(\))[^\n]*?-[^\n]*?<\s*0\.(?:0\d|1\d?)\b')
_pham_val = list()
for handle in sorted(TESTS_val.glob('test_*.py')):
    if handle.name == 'test_ci_noi_ro_test_do.py':
        continue
    for idx, dong_val in enumerate(handle.read_text(encoding='utf-8').split('\n'), 1):
        if _HEP_val.search(dong_val):
            _pham_val.append(f'{handle.name}:{idx}')
verify(
    'CANARY: không test nào chốt thời gian trôi dưới 0.2s (đó là đo tốc độ máy)',
    not _pham_val,
    _pham_val[:5],
)

print('')
if _breaks:
    print(f'ĐỎ {len(_breaks)} mục: ' + '; '.join(_breaks[:4]))
    raise SystemExit(1)
print('Tất cả xanh.')
