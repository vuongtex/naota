"""Hai phần nhỏ đi cùng việc gói ghi năng lực vào brain: token cho kho riêng và nhãn nguồn.

    python tests/run.py goi_vao_brain

Chạy không cần pytest, không ra mạng, không dùng brain thật.

Phần chính (cài, cập nhật, gỡ agent, workflow, skill trong brain mà không bao giờ mất chữ người
dùng tự viết) nay nằm ở test_pack_content.py và test_pack_content_wiring.py.

File này giữ: token cho kho riêng (mã hoá khi lưu, gửi bằng header, BỎ khi bị chuyển hướng sang
host khác), nhãn nguồn chính chủ / cộng đồng, và các dòng chữ của màn hình xác nhận, màn hình gỡ.
"""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import json
import re
import sys

failed = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failed.append(label)


def text_of(path):
    return path.read_text(encoding='utf-8')


# ─────────────── Token cho kho riêng ───────────────
import config as cfgmod  # noqa: E402
import packs_fetch  # noqa: E402

expect('packs.tokens có trong danh sách trường mã hoá', 'packs.tokens.*' in cfgmod._SECRET_PATHS)
sample = {'packs': {'tokens': {'a.dev': 'x', 'b.dev': 'y'}}}
expect(
    'bộ duyệt secret hiểu được dấu *',
    [key for _path, key in cfgmod._secret_keys(sample, 'packs.tokens.*')] == ['a.dev', 'b.dev'],
)
expect(
    'đường dẫn không có * vẫn chạy như trước',
    cfgmod._secret_keys({'model': {'openrouter_key': 'k'}}, 'model.openrouter_key')[0][1]
    == 'openrouter_key',
)

real_read = cfgmod.read_settings
try:
    cfgmod.read_settings = lambda: {'packs': {'tokens': {'github.com': 'tk1', 'gitlab.com': 'tk2'}}}
    expect(
        'token được tra theo đúng tên máy',
        packs_fetch.token_cho('https://github.com/a/b.zip') == 'tk1',
    )
    expect('tên máy lạ thì không có token', packs_fetch.token_cho('https://khac.dev/x.zip') == '')
    expect(
        'GitHub nhận header Authorization',
        packs_fetch.header_xac_thuc('https://github.com/a') == {'Authorization': 'Bearer tk1'},
    )
    expect(
        'GitLab nhận header PRIVATE-TOKEN',
        packs_fetch.header_xac_thuc('https://gitlab.com/a') == {'PRIVATE-TOKEN': 'tk2'},
    )
finally:
    cfgmod.read_settings = real_read

fetch_src = text_of(SERVER / 'packs_fetch.py')
expect(
    'token gửi qua HEADER, không ghép vào URL',
    'header_xac_thuc' in fetch_src and '://' + '{tk}' not in fetch_src,
)
# Mang token của host cũ sang host mới là kiểu rò token kinh điển: chỉ một lần chuyển hướng do
# phía bên kia điều khiển là token đi theo luôn.
at = fetch_src.index('if httpx.URL(target).host != previous_host:')
window = fetch_src[at : at + 500]
expect(
    'bị chuyển hướng sang tên máy KHÁC thì gỡ bỏ header xác thực',
    'Authorization' in window and 'PRIVATE-TOKEN' in window,
)

route_src = text_of(SERVER / 'routes' / 'packs.py')
expect('có endpoint để quản lý token', "@router.post('/packs/token')" in route_src)
at = route_src.index('packs_token_list')
# Chỉ được trả TÊN MÁY, tuyệt đối không trả giá trị token. Soi riêng câu return chứ không quét cả
# thân hàm, vì chữ "token" còn nằm trong khoá `tokens` của dòng đọc cấu hình.
returns = [
    ln.strip() for ln in route_src[at : at + 500].splitlines() if ln.strip().startswith('return ')
]
leaks = [ln for ln in returns if 'tokens[' in ln or '.values()' in ln or 'tokens}' in ln]
expect(
    'danh sách token KHÔNG bao giờ lộ giá trị',
    "return {'hosts': sorted(tokens)}" in returns and not leaks,
)

# ─────────────── Nhãn nguồn và cảnh báo gói cộng đồng ───────────────
store_js = text_of(DASHBOARD / 'packs.js')
# Chữ tiếng Việt của trang kho đã dời sang từ điển i18n; giao diện chỉ gọi tw("khoa").
# Nên mỗi điều dưới đây kiểm ĐỦ HAI PHÍA: packs.js gọi đúng khoá, VÀ vi.json giữ đúng câu.
# Thiếu phía trước thì gỡ hẳn dòng chữ khỏi giao diện vẫn xanh; thiếu phía sau thì đổi câu sang
# nghĩa ngược lại vẫn xanh.
vi = json.loads(text_of(DASHBOARD / 'i18n' / 'vi.json'))


def vi_has(key, *parts):
    value = vi.get(key, '')
    return all(p in value for p in parts)


# Thẻ bỏ nhãn chính chủ / cộng đồng; gói cộng đồng còn bộ lọc riêng (bên dưới) và lời cảnh báo
# riêng trên màn hình xác nhận.
expect(
    'thẻ trong kho không còn nhãn chính chủ / cộng đồng',
    "tw('store.verified')" not in store_js
    and "tw('store.community')" in store_js
    # Nhãn gói cộng đồng: nói đó là hàng do người dùng góp (chữ cũ "cộng đồng", chữ mới
    # "người dùng góp"); phải là một trong hai nghĩa đó, không phải chữ bất kỳ.
    and (vi_has('store.community', 'cộng đồng') or vi_has('store.community', 'người dùng')),
)
# Bộ lọc nguồn chuyển từ hàng tab riêng xuống cột nhóm bên trái (bố cục mới) nhưng KHÔNG được mất:
# kho càng lớn thì "chỉ xem hàng cộng đồng" càng là bộ lọc người ta tìm trước. ("Cộng đồng" ở đây là
# GIÁ TRỊ lọc, vừa đem so vừa là payload data-kho-nhom, nên cố ý không dịch và vẫn nằm trong .js.)
expect(
    'lọc riêng được hàng cộng đồng',
    'case GROUP_COMMUNITY:' in store_js and "const GROUP_COMMUNITY = 'Cộng đồng';" in store_js,
)
# Danh sách nhóm nuôi cả cột bên phải lẫn ô <select> trên điện thoại.
expect(
    'lối lọc ấy chỉ hiện khi kho thật sự có hàng cộng đồng',
    re.search(r'if \(community\) rows\.push\(\[GROUP_COMMUNITY', store_js) is not None,
)
expect(
    'gói cộng đồng có lời cảnh báo riêng ở màn hình xác nhận',
    "tw('store.inspect.community.body')" in store_js
    and vi_has('store.inspect.community.body', 'chưa qua ', 'kiểm duyệt'),
)
expect('màn hình xác nhận kể rõ gói sẽ ghi gì vào bộ não', 'vaultSummary' in store_js)
expect(
    'và nói rõ khi trùng tên thì Naota giữ bản của bạn',
    "tw('store.inspect.vault_note')" in store_js
    and vi_has('store.inspect.vault_note', 'giữ bản của bạn'),
)
expect(
    'hộp gỡ kể rõ thứ được giữ vì đã sửa',
    "tw('store.rm.kept')" in store_js and vi_has('store.rm.kept', 'giữ', 'sửa'),
)
expect('lúc cài có gửi kèm brain đang mở', 'currentBrainPath' in store_js)

install_src = text_of(SERVER / 'pack_install.py')
expect('trình cài nhận brain để ghi năng lực vào', 'brain_root' in install_src)
expect(
    'và gọi phần dọn năng lực trong brain khi gỡ',
    'pack_content_glue.content().remove(pid)' in install_src,
)

if failed:
    print(f'\nFAIL - test_goi_vao_brain: {len(failed)} lỗi: {failed}')
    sys.exit(1)
print('\nOK - test_goi_vao_brain: tất cả pass')
