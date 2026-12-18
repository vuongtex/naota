"""Chữ phía SERVER theo ngôn ngữ giao diện của THIẾT BỊ đang gọi.

    python tests/run.py chu_theo_thiet_bi

`ui_lang` trong settings là chung cả máy, còn ngôn ngữ giao diện là theo từng
trình duyệt. Nên dashboard đặt cookie `naota_lang`, middleware gán nó cho
request, và `localefmt.chu()` chọn bản chữ theo đó. Test này canh ba chỗ dễ
hỏng:
  - thứ tiếng thứ ba rơi về tiếng Việt thay vì tiếng Anh;
  - request không có cookie (Telegram, script, test cũ) bị đổi sang tiếng Anh;
  - middleware bị gỡ hoặc đặt sai chỗ nên cookie không tới được endpoint."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-chu-'))
import lang_registry  # noqa: E402
import localefmt  # noqa: E402

_breaks = []


def verify(ten_val, good, chi_tiet='') -> None:
    print(f"{'ok  ' if good else 'FAIL'} {ten_val}" + ('' if good else f'  [{chi_tiet}]'))
    if not good:
        _breaks.append(ten_val)


BAN = {'vi': 'Xin chào', 'en': 'Hello'}
verify('chon_ban_dich: đúng ngôn ngữ', lang_registry.chon_ban_dich('vi', BAN) == 'Xin chào')
verify(
    'chon_ban_dich: mã đủ (en-US) vẫn nhận', lang_registry.chon_ban_dich('en-US', BAN) == 'Hello'
)
verify(
    'chon_ban_dich: thứ tiếng chưa có -> tiếng Anh',
    lang_registry.chon_ban_dich('ja', BAN) == 'Hello',
)
verify(
    'chon_ban_dich: thiếu bản tiếng Anh -> bản còn lại, không rỗng',
    lang_registry.chon_ban_dich('ja', {'vi': 'Chỉ có tiếng Việt'}) == 'Chỉ có tiếng Việt',
)

# Không cookie: giữ đúng hành vi cũ (ui_lang của máy, mặc định tiếng Việt).
# Đây là điều giữ cho hàng trăm test cũ đang soi chữ tiếng Việt khỏi đỏ, và
# cho Telegram khỏi đổi ngôn ngữ.
verify('không cookie -> mặc định của máy', localefmt.chu('Đã lưu', 'Saved') == 'Đã lưu')

cred = localefmt.dat_ngon_ngu_yeu_cau('en')
verify('cookie en -> tiếng Anh', localefmt.chu('Đã lưu', 'Saved') == 'Saved')
verify('biến được thay', localefmt.chu('Đã lưu {n} mục', 'Saved {n} items', n=3) == 'Saved 3 items')
verify(
    'chữ có ngoặc nhọn mà không truyền biến thì giữ nguyên',
    localefmt.chu('{a}', '{json}') == '{json}',
)
verify(
    'thiếu biến thì trả chữ thô, không ném lỗi',
    localefmt.chu('{n} mục', '{n} items') == '{n} items',
)
localefmt.bo_ngon_ngu_yeu_cau(cred)
verify('gỡ cookie xong quay về mặc định', localefmt.chu('Đã lưu', 'Saved') == 'Đã lưu')

cred = localefmt.dat_ngon_ngu_yeu_cau('rác')
verify('cookie rác -> coi như không có', localefmt.ngon_ngu_giao_dien() == lang_registry.MAC_DINH)
localefmt.bo_ngon_ngu_yeu_cau(cred)

try:
    from fastapi.testclient import TestClient
    import main

    hits_val = [ret for ret in main.app.routes if getattr(ret, 'path', '') == '/__test_chu']
    if not hits_val:

        @main.app.get('/__test_chu')
        def _test_chu():
            return {'chu': localefmt.chu('Xin chào', 'Hello')}

    ch2 = TestClient(main.app, base_url='http://localhost')
    verify(
        'app: không cookie -> tiếng Việt', ch2.get('/__test_chu').json().get('chu') == 'Xin chào'
    )
    ch2.cookies.set('naota_lang', 'en')
    verify(
        'app: cookie naota_lang=en -> tiếng Anh',
        ch2.get('/__test_chu').json().get('chu') == 'Hello',
    )
    ch2.cookies.set('naota_lang', 'vi')
    verify(
        'app: cookie naota_lang=vi -> tiếng Việt',
        ch2.get('/__test_chu').json().get('chu') == 'Xin chào',
    )
    # Nguồn của ui_lang: dashboard tự ghi theo trình duyệt thì đánh dấu
    # "tu_dong", người chọn thì "chon". Thiết bị khác chỉ bị áp giá trị người
    # CHỌN (console.js), không thì người ghé đầu tiên quyết định ngôn ngữ của
    # mọi người.
    ch2.post('/settings', data={'section': 'locale', 'data': '{"ui_lang":"en","tu_dong":true}'})
    lc = ch2.get('/settings').json()['locale']
    verify(
        'app: ui_lang tự ghi -> nguồn tu_dong',
        lc.get('ui_lang') == 'en' and lc.get('ui_lang_nguon') == 'tu_dong',
        lc,
    )
    ch2.post('/settings', data={'section': 'locale', 'data': '{"ui_lang":"vi"}'})
    lc = ch2.get('/settings').json()['locale']
    verify(
        'app: ui_lang người chọn -> nguồn chon',
        lc.get('ui_lang') == 'vi' and lc.get('ui_lang_nguon') == 'chon',
        lc,
    )
except Exception as exc:  # noqa: BLE001
    verify('app: nạp được main để thử middleware', False, f'{type(exc).__name__}: {exc}')

import glob  # noqa: E402
import fastyaml  # noqa: E402
import plugins_host  # noqa: E402

_thieu = [
    handle
    for handle in glob.glob(str(ROOT / 'system' / 'plugins' / '*' / 'plugin.yaml'))
    if not (lambda m: m.get('name_en') and m.get('description_en'))(
        fastyaml.safe_load(open(handle, encoding='utf-8').read()) or {}
    )
]
verify('mọi plugin đi kèm app có name_en + description_en', not _thieu, _thieu[:3])
_mat = {'name': 'Thời gian & ngày', 'name_en': 'Date & time'}
verify(
    'plugin: không cookie -> tên gốc',
    plugins_host._theo_ngon_ngu(_mat, 'name', _mat['name']) == 'Thời gian & ngày',
)
cred = localefmt.dat_ngon_ngu_yeu_cau('en')
verify(
    'plugin: cookie en -> name_en',
    plugins_host._theo_ngon_ngu(_mat, 'name', _mat['name']) == 'Date & time',
)
verify(
    'plugin: thiếu bản dịch -> tên gốc',
    plugins_host._theo_ngon_ngu({'name': 'X'}, 'name', 'X') == 'X',
)
localefmt.bo_ngon_ngu_yeu_cau(cred)

print()
if _breaks:
    print(f'THẤT BẠI {len(_breaks)}: {_breaks}')
    raise SystemExit(1)
print('OK - test_chu_theo_thiet_bi: tất cả pass')
