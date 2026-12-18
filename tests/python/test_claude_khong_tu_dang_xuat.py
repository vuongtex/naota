"""Claude Code hết "thi thoảng tự đăng xuất": vệ sĩ credentials + kill có ân
hạn.

    python tests/run.py claude_khong_tu_dang_xuat     (KHÔNG mạng, KHÔNG cần cài claude)

Lỗi đã gặp: thi thoảng Claude Code bị đăng xuất phải đăng nhập lại, còn ChatGPT
thì không bao giờ. Bất đối xứng đó chính là manh mối: token ChatGPT do CHÍNH
NAOTA giữ và ghi nguyên tử; còn Claude CLI TỰ quản ~/.claude/.credentials.json
và tự ghi lại mỗi lần refresh OAuth - trong khi Naota chạy nhiều tiến trình
claude song song VÀ có watchdog SIGKILL tiến trình treo. Kill rơi đúng lúc CLI
đang ghi file token là file cụt nửa chừng, lượt sau CLI đọc không ra và coi như
chưa đăng nhập. Repo còn ghi sẵn bài học cùng họ ở connect_health.py: "tự
refresh làm user bị đăng xuất".

Vá 2 tầng, test ghim cả hai:
1. _kill_tree: TERM cả nhóm trước, chờ ân hạn cho tiến trình kịp đóng file, lì mới KILL.
2. giu_credentials: bản lành → sao lưu; file hỏng/mất → phục hồi từ sao lưu + hô to;
   đăng xuất CHỦ ĐỘNG → xoá sao lưu, không "hồi sinh" phiên người dùng vừa ngắt."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


import claude_cli  # noqa: E402

secret_cred_LANH = json.dumps(
    {
        'claudeAiOauth': {
            'accessToken': 'sk-ant-test',
            'refreshToken': 'rt-test',
            'expiresAt': 9999999999,
        }
    }
)

_tmp_dir = tempfile.TemporaryDirectory()
_base_dir = Path(_tmp_dir.name)
(_base_dir / '.claude').mkdir()
_that_base_dir = claude_cli._home_dir
claude_cli._home_dir = lambda: _base_dir
try:
    pth = _base_dir / '.claude' / '.credentials.json'
    second = _base_dir / '.claude' / '.credentials.json.naota-bak'

    # == 0. Máy chưa từng đăng nhập (macOS Keychain cũng rơi vào đây) → im lặng ==
    verify('chưa có file + chưa có sao lưu → không làm gì', claude_cli.giu_credentials() == '')
    verify('không tự đẻ file', not pth.exists() and not second.exists())

    # == 1. Bản lành → sao lưu ==
    pth.write_text(secret_cred_LANH, encoding='utf-8')
    verify('bản lành → sao lưu', claude_cli.giu_credentials() == 'backup')
    verify('bản sao lưu đúng nội dung', second.read_text(encoding='utf-8') == secret_cred_LANH)
    verify('không đổi thì không ghi lại', claude_cli.giu_credentials() == '')

    # == 2. File CỤT NỬA CHỪNG (kill giữa lúc ghi) → phục hồi ==
    pth.write_text(secret_cred_LANH[: len(secret_cred_LANH) // 2], encoding='utf-8')  # JSON đứt đôi
    verify('CANARY: file hỏng → PHỤC HỒI từ sao lưu', claude_cli.giu_credentials() == 'restore')
    verify('nội dung về lại nguyên bản lành', pth.read_text(encoding='utf-8') == secret_cred_LANH)

    # == 3. File BIẾN MẤT → phục hồi ==
    pth.unlink()
    verify('CANARY: file mất → phục hồi', claude_cli.giu_credentials() == 'restore')
    verify('file sống lại', _secret_cred := pth.read_text(encoding='utf-8') == secret_cred_LANH)

    # == 4. Đăng xuất TỬ TẾ (JSON lành, không còn token) → tôn trọng, xoá sao lưu ==
    pth.write_text(json.dumps({'claudeAiOauth': {}}), encoding='utf-8')
    verify(
        'CANARY: đăng xuất chủ động → xoá sao lưu, KHÔNG hồi sinh',
        claude_cli.giu_credentials() == 'logout' and not second.exists(),
    )
    verify('vòng sau cũng không phục hồi gì', claude_cli.giu_credentials() in ('logout', ''))
finally:
    claude_cli._home_dir = _that_base_dir
    _tmp_dir.cleanup()

# == 5. _kill_tree: TERM trước, KILL sau ==
if os.name == 'nt':
    print('ok   (bỏ qua phần kill - Windows dùng taskkill /T)')
else:
    ngoan_val = subprocess.Popen(
        ['bash', '-c', "trap 'exit 7' TERM; sleep 300 & wait"], start_new_session=True
    )
    time.sleep(0.3)
    # Buộc vào ÂN HẠN thật thay vì một con số chép tay. Bản cũ chốt 2.5s, mà
    # ân hạn chỉ 2.0s - tức là ngưỡng ấy nằm NGOÀI ân hạn nên nó xanh kể cả
    # khi tiến trình ăn trọn ân hạn rồi mới bị KILL, đúng thứ nó sinh ra để
    # bắt. Thoát tử tế thì vòng chờ nhả ngay ở nhịp 0.1s đầu tiên, nên "dưới
    # trọn ân hạn" vừa đúng ý vừa dư biên gấp nhiều lần.
    AN_HAN_S_val = 2.0
    t0_val = time.time()
    claude_cli._kill_tree(ngoan_val, grace_s=AN_HAN_S_val)
    mat_val = time.time() - t0_val
    verify(
        'CANARY: tiến trình bắt TERM được thoát TỬ TẾ (kịp đóng file token)',
        ngoan_val.poll() is not None and ngoan_val.returncode == 7,
    )
    verify(
        f'và thoát nhanh, KHÔNG cần hết ân hạn {AN_HAN_S_val}s (thật: {mat_val:.2f}s)',
        mat_val < AN_HAN_S_val,
    )

    li_val = subprocess.Popen(['bash', '-c', "trap '' TERM; sleep 300"], start_new_session=True)
    time.sleep(0.3)
    claude_cli._kill_tree(li_val, grace_s=0.6)
    time.sleep(0.3)
    verify('tiến trình lì vẫn bị KILL sau ân hạn', li_val.poll() is not None)

# == 6. Dây nối ==
code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
verify('server có vòng vệ sĩ định kỳ', 'giu_credentials' in code_text)
code_text_c = (SERVER / 'claude_cli.py').read_text(encoding='utf-8')
verify(
    'Ngắt trên UI xoá luôn bản sao lưu (tôn trọng ý người dùng)',
    '_cred_bak_path().unlink' in code_text_c,
)
verify('mất đăng nhập thật thì log CÓ GIỜ để truy vết', 'ĐÃ ĐĂNG XUẤT' in code_text_c)

if _breaks:
    print(f'\nFAIL {len(_breaks)} muc: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('\nOK - test_claude_khong_tu_dang_xuat: tat ca pass')
