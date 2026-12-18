"""Trang .html chia sẻ không còn chết vì localStorage.

    python tests/run.py chia_se_kho_luu_tru

Lỗi đã gặp: app .html chia sẻ qua `/s/<token>/` mở ra TRẮNG TRANG, trong khi tab
Network xanh hết và `data.json` bên cạnh đã tải xong.

Nguyên nhân nằm ở chính chốt an toàn của tính năng. `CSP_HTML` cố ý không có
`allow-same-origin`, nên trang nhận gốc "null"; mà theo chuẩn, tài liệu gốc null
KHÔNG có kho lưu trữ - chạm vào `window.localStorage` là trình duyệt ném
SecurityError. Lỗi ném ở DÒNG ĐẦU chạm vào kho nên nó giết cả script, chứ không
chỉ hỏng cái tính năng nhớ tông màu. Mà lưu một bộ lọc hay một tông màu thì gần
như mọi trang dashboard do AI viết đều làm.

Ba điểm đáng canh, vì cả ba đều có cách làm sai trông hợp lý hơn:

1. CHỖ CHÈN. Bản vá phải chạy TRƯỚC mọi script của trang. Nhét trước `<!doctype>` là trình
   duyệt rơi vào chế độ quirks và bố cục của người ta vỡ - đổi một lỗi lấy một lỗi khác.

2. CHỈ VÁ KHI CẦN. Trang mở ở nơi có kho thật thì phải giữ kho thật, không thì dữ liệu người
   ta đã lưu bỗng biến mất sau một bản cập nhật.

3. KHÔNG NỚI LỚP CÁCH LY. Cách "dễ" là thêm `allow-same-origin` vào CSP; làm thế là gỡ đúng
   cái chốt khiến Naota dám phục vụ HTML người dùng viết trên cùng tên miền với dashboard.
   Test này khoá chuyện đó lại."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile

_condition = tempfile.mkdtemp(prefix='naota-cskl-')
_BRAINS = tempfile.mkdtemp(prefix='naota-cskl-brains-')
os.environ['NAOTA_STATE_DIR'] = _condition
os.environ['BRAINS_DIR'] = _BRAINS

knowledge = os.path.join(_BRAINS, 'brain')
os.makedirs(os.path.join(knowledge, 'apps'), exist_ok=True)
with open(os.path.join(knowledge, 'apps', 'bang.html'), 'w', encoding='utf-8') as handle:
    handle.write(
        '<!doctype html><html><head><meta charset="utf-8"><title>Bảng</title></head>'
        "<body><h1>Bảng giá</h1><script>localStorage.setItem('tong','toi')</script>"
        '</body></html>'
    )
with open(os.path.join(knowledge, 'ghi-chu.md'), 'w', encoding='utf-8') as handle:
    handle.write('# Ghi chú\n\nChữ thường.\n')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import share_render  # noqa: E402

breaks = []


def verify(ten_val, dk_val, add='') -> None:
    print(
        ('ok   ' if dk_val else 'FAIL ')
        + ten_val
        + (('  [' + str(add) + ']') if not dk_val and add else '')
    )
    if not dk_val:
        breaks.append(ten_val)


# ------------------------------------ 1. Chỗ chèn: trước mọi script, sau
# doctype ------------------------------------
VA_val = share_render.chen_polyfill_luu_tru

ret = VA_val(
    '<!doctype html><html><head><title>x</title></head><body><script>a()</script></body></html>'
)
verify(
    'có <head> thì chèn ngay sau <head>',
    ret.index('__naota_thu__') > ret.index('<head>')
    and ret.index('__naota_thu__') < ret.index('<title>'),
    ret[:120],
)
verify('và vẫn đứng trước script của trang', ret.index('__naota_thu__') < ret.index('a()'))

r2_val = VA_val('<!doctype html><h1>App</h1><script>a()</script>')
verify(
    'không có <head> thì chèn sau doctype',
    r2_val.lower().startswith('<!doctype html>'),
    r2_val[:60],
)
verify('và vẫn trước script của trang', r2_val.index('__naota_thu__') < r2_val.index('a()'))

r3_val = VA_val('<html><body>x</body></html>')
verify(
    'không doctype nhưng có <html> thì chèn sau <html>',
    r3_val.index('__naota_thu__') > r3_val.index('<html>'),
    r3_val[:80],
)

r4_val = VA_val('<div>manh vun</div>')
verify(
    'mảnh HTML rời cũng vá được',
    '__naota_thu__' in r4_val and r4_val.endswith('<div>manh vun</div>'),
)

for goc_val in ('<!doctype html><html><head></head></html>', '<!DOCTYPE HTML><html></html>'):
    verify(
        'doctype vẫn đứng đầu file sau khi vá (không rơi vào quirks mode)',
        VA_val(goc_val).lstrip().lower().startswith('<!doctype'),
        VA_val(goc_val)[:40],
    )

verify(
    'bản vá là script nội tuyến, không tải gì từ ngoài',
    '<script>' in share_render.POLYFILL_LUU_TRU and 'src=' not in share_render.POLYFILL_LUU_TRU,
)

# ------------------------------------ 2. Chạy thật qua route /s/<token>/
# ------------------------------------
main.cfgmod.gate_active = lambda: False
ch2 = TestClient(main.app, base_url='http://127.0.0.1')

rs = ch2.post('/share/create', json={'brain': knowledge, 'path': 'apps/bang.html'})
cred = (rs.json() or {}).get('token', '')
verify('chia sẻ được trang .html', bool(cred), rs.text[:160])

hdr = ch2.get('/s/' + cred + '/')
verify('mở được trang', hdr.status_code == 200, hdr.status_code)
verify('nội dung của người dùng còn NGUYÊN VĂN', '<h1>Bảng giá</h1>' in hdr.text)
verify('bản vá kho lưu trữ được chèn vào', '__naota_thu__' in hdr.text)
verify(
    'và đứng trước script của trang',
    hdr.text.index('__naota_thu__') < hdr.text.index('localStorage.setItem'),
)

# Đây là cái chốt chính của cả tính năng chia sẻ. Thêm allow-same-origin để
# "chữa" localStorage là trao cookie đăng nhập của chủ cho một file .html do
# AI viết.
csp = hdr.headers.get('content-security-policy') or ''
verify(
    'CSP KHÔNG hề nới ra: vẫn sandbox, vẫn không allow-same-origin',
    'sandbox' in csp and 'allow-same-origin' not in csp,
    csp,
)

# Trang .md/.txt do server tự dựng, không có script nào và bị cách ly chặt hơn
# (CSP_TINH). Nhét một thẻ <script> vào đó là phá đúng cái tính chất ấy.
rm = ch2.post('/share/create', json={'brain': knowledge, 'path': 'ghi-chu.md'})
mat = ch2.get('/s/' + (rm.json() or {}).get('token', ''))
verify('trang .md KHÔNG bị chèn script', '<script' not in mat.text.lower(), mat.text[:120])
verify(
    'và vẫn cách ly ở mức chặt nhất',
    (mat.headers.get('content-security-policy') or '') == share_render.CSP_TINH,
)

# ------------------------------------ 3. Hành vi của chính đoạn script
# ------------------------------------ Chạy THẬT bằng node (kho hỏng thì thay,
# kho thật thì giữ nguyên, thăm dò không để lại rác): xem
# tests/js/test_kho_luu_tru_trang_chia_se.js. Ở đây chỉ canh hai tính chất
# thuộc về phía máy chủ.
verify(
    'bản vá thăm dò bằng một lượt ghi-rồi-xoá thật, không chỉ xem biến có tồn tại',
    'setItem(' in share_render.POLYFILL_LUU_TRU and 'removeItem(' in share_render.POLYFILL_LUU_TRU,
)
verify(
    'vá cả sessionStorage chứ không riêng localStorage',
    'sessionStorage' in share_render.POLYFILL_LUU_TRU
    and 'localStorage' in share_render.POLYFILL_LUU_TRU,
)

if breaks:
    print(f'\nFAIL {len(breaks)} muc: ' + ', '.join(breaks))
    raise SystemExit(1)
print('\nOK - test_chia_se_kho_luu_tru: tat ca pass')
