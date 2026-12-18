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

1. CHỖ CHÈN. Bản vá phải chạy TRƯỚC mọi script của trang. Nhét trước
   `<!doctype>` là trình duyệt rơi vào chế độ quirks và bố cục của người ta vỡ -
   đổi một lỗi lấy một lỗi khác.

2. CHỈ VÁ KHI CẦN. Trang mở ở nơi có kho thật thì phải giữ kho thật, không thì
   dữ liệu người ta đã lưu bỗng biến mất sau một bản cập nhật.

3. KHÔNG NỚI LỚP CÁCH LY. Cách "dễ" là thêm `allow-same-origin` vào CSP; làm thế
   là gỡ đúng cái chốt khiến Naota dám phục vụ HTML người dùng viết trên cùng
   tên miền với dashboard. Test này khoá chuyện đó lại.
"""

import _paths  # noqa: F401
import os
import tempfile

_STATE = tempfile.mkdtemp(prefix='naota-cskl-')
_BRAINS = tempfile.mkdtemp(prefix='naota-cskl-brains-')
os.environ['NAOTA_STATE_DIR'] = _STATE
os.environ['BRAINS_DIR'] = _BRAINS

BRAIN = os.path.join(_BRAINS, 'brain')
os.makedirs(os.path.join(BRAIN, 'apps'), exist_ok=True)
with open(os.path.join(BRAIN, 'apps', 'bang.html'), 'w', encoding='utf-8') as out:
    out.write(
        '<!doctype html><html><head><meta charset="utf-8"><title>Bảng</title></head>'
        "<body><h1>Bảng giá</h1><script>localStorage.setItem('tong','toi')</script>"
        '</body></html>'
    )
with open(os.path.join(BRAIN, 'ghi-chu.md'), 'w', encoding='utf-8') as out:
    out.write('# Ghi chú\n\nChữ thường.\n')

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import share_render  # noqa: E402

fails = []


def check(ten, cond, them='') -> None:
    print(
        ('ok   ' if cond else 'FAIL ')
        + ten
        + (('  [' + str(them) + ']') if not cond and them else '')
    )
    if not cond:
        fails.append(ten)


# ------------------------------------ 1. Chỗ chèn: trước mọi script, sau
# doctype ------------------------------------
inject_polyfill = share_render.chen_polyfill_luu_tru

html = inject_polyfill(
    '<!doctype html><html><head><title>x</title></head><body><script>a()</script></body></html>'
)
check(
    'có <head> thì chèn ngay sau <head>',
    html.index('__naota_thu__') > html.index('<head>')
    and html.index('__naota_thu__') < html.index('<title>'),
    html[:120],
)
check('và vẫn đứng trước script của trang', html.index('__naota_thu__') < html.index('a()'))

html_script = inject_polyfill('<!doctype html><h1>App</h1><script>a()</script>')
check(
    'không có <head> thì chèn sau doctype',
    html_script.lower().startswith('<!doctype html>'),
    html_script[:60],
)
check(
    'và vẫn trước script của trang', html_script.index('__naota_thu__') < html_script.index('a()')
)

html_plain = inject_polyfill('<html><body>x</body></html>')
check(
    'không doctype nhưng có <html> thì chèn sau <html>',
    html_plain.index('__naota_thu__') > html_plain.index('<html>'),
    html_plain[:80],
)

html_div = inject_polyfill('<div>manh vun</div>')
check(
    'mảnh HTML rời cũng vá được',
    '__naota_thu__' in html_div and html_div.endswith('<div>manh vun</div>'),
)

for goc in ('<!doctype html><html><head></head></html>', '<!DOCTYPE HTML><html></html>'):
    check(
        'doctype vẫn đứng đầu file sau khi vá (không rơi vào quirks mode)',
        inject_polyfill(goc).lstrip().lower().startswith('<!doctype'),
        inject_polyfill(goc)[:40],
    )

check(
    'bản vá là script nội tuyến, không tải gì từ ngoài',
    '<script>' in share_render.POLYFILL_LUU_TRU and 'src=' not in share_render.POLYFILL_LUU_TRU,
)

# ------------------------------------ 2. Chạy thật qua route /s/<token>/
# ------------------------------------
main.cfgmod.gate_active = lambda: False
client = TestClient(main.app, base_url='http://127.0.0.1')

rs = client.post('/share/create', json={'brain': BRAIN, 'path': 'apps/bang.html'})
TOK = (rs.json() or {}).get('token', '')
check('chia sẻ được trang .html', bool(TOK), rs.text[:160])

page = client.get('/s/' + TOK + '/')
check('mở được trang', page.status_code == 200, page.status_code)
check('nội dung của người dùng còn NGUYÊN VĂN', '<h1>Bảng giá</h1>' in page.text)
check('bản vá kho lưu trữ được chèn vào', '__naota_thu__' in page.text)
check(
    'và đứng trước script của trang',
    page.text.index('__naota_thu__') < page.text.index('localStorage.setItem'),
)

# Đây là cái chốt chính của cả tính năng chia sẻ. Thêm allow-same-origin để
# "chữa" localStorage là trao cookie đăng nhập của chủ cho một file .html do
# AI viết.
csp = page.headers.get('content-security-policy') or ''
check(
    'CSP KHÔNG hề nới ra: vẫn sandbox, vẫn không allow-same-origin',
    'sandbox' in csp and 'allow-same-origin' not in csp,
    csp,
)

# Trang .md/.txt do server tự dựng, không có script nào và bị cách ly chặt hơn
# (CSP_TINH). Nhét một thẻ <script> vào đó là phá đúng cái tính chất ấy.
rm = client.post('/share/create', json={'brain': BRAIN, 'path': 'ghi-chu.md'})
shared = client.get('/s/' + (rm.json() or {}).get('token', ''))
check('trang .md KHÔNG bị chèn script', '<script' not in shared.text.lower(), shared.text[:120])
check(
    'và vẫn cách ly ở mức chặt nhất',
    (shared.headers.get('content-security-policy') or '') == share_render.CSP_TINH,
)

# ------------------------------------ 3. Hành vi của chính đoạn script
# ------------------------------------ Chạy THẬT bằng node (kho hỏng thì thay,
# kho thật thì giữ nguyên, thăm dò không để lại rác): xem
# tests/js/test_kho_luu_tru_trang_chia_se.js. Ở đây chỉ canh hai tính chất
# thuộc về phía máy chủ.
check(
    'bản vá thăm dò bằng một lượt ghi-rồi-xoá thật, không chỉ xem biến có tồn tại',
    'setItem(' in share_render.POLYFILL_LUU_TRU and 'removeItem(' in share_render.POLYFILL_LUU_TRU,
)
check(
    'vá cả sessionStorage chứ không riêng localStorage',
    'sessionStorage' in share_render.POLYFILL_LUU_TRU
    and 'localStorage' in share_render.POLYFILL_LUU_TRU,
)

if fails:
    print(f'\nFAIL {len(fails)} muc: ' + ', '.join(fails))
    raise SystemExit(1)
print('\nOK - test_chia_se_kho_luu_tru: tat ca pass')
