"""Giao diện tên giọng đọc dễ hiểu và trình hướng dẫn gắn tên miền: kiểm trên mã nguồn.

Chạy từ gốc kho:  .venv/Scripts/python.exe tests/python/test_domain_setup_ui.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
from _paths import MAIN_PARTS, main_family_source  # noqa: E402  (họ main.py)
import json


def read(*parts):
    return ROOT.joinpath(*parts).read_text(encoding='utf-8')


INDEX = read('dashboard', 'index.html')
BRANDING = read('dashboard', 'branding.js')
# Test này đối chiếu chuỗi trong mã nguồn để xác nhận backend có lo vài tình huống. Các nhóm
# route đang được tách dần từ main.py sang thư mục routes/, nên nếu chỉ đọc main.py thì mỗi lần
# tách một khối test lại đỏ oan. Ghép main.py với mọi file trong routes/ để test bám theo hành vi
# còn đó, không bám theo vị trí của nó.
ROUTE_FILES = sorted(SERVER.joinpath('routes').glob('*.py'))
MAIN = '\n'.join(
    [
        main_family_source(),
        *(
            path.read_text(encoding='utf-8')
            for path in ROUTE_FILES
            if f'routes/{path.name}' not in MAIN_PARTS
        ),
    ]
)
HOSTINGER = read('docker-compose.hostinger.yml')
VPS = read('docker-compose.yml')
DOC = read('docs', '15-thuong-hieu-ten-mien.md')
VI = json.loads(read('dashboard', 'i18n', 'vi.json'))

failures = []


def check(name: str, condition: bool) -> None:
    print(f"{'PASS' if condition else 'FAIL'}: {name}")
    if not condition:
        failures.append(name)


def voice_kept(dict_key, friendly, edge_code):
    """The friendly name lives in the dictionary, the Edge voice code stays in index.html."""
    return friendly in VI.get(dict_key, '') and f'value="{edge_code}"' in INDEX


# Tên giọng đã chuyển từ HTML sang từ điển (nút radio thành ô chọn, nhãn lấy theo data-i18n), còn
# mã giọng vẫn phải ở nguyên trong index.html.
check(
    'UI ghi đúng tên giọng Hoài My và giữ mã Edge',
    voice_kept('qs.voice_opt_hoaimy', 'Hoài My', 'vi-VN-HoaiMyNeural'),
)
check(
    'UI đổi NamMinh thành Nam Minh nhưng giữ mã Edge',
    voice_kept('qs.voice_opt_namminh', 'Nam Minh', 'vi-VN-NamMinhNeural'),
)
# Chữ của nút đã sang từ điển (khoá qs.domain_save). Nút #luuDomain phải gọi đúng khoá, chữ mặc định
# trong HTML phải khớp vi.json (đã thoát &), và câu trong khoá phải nói cả hai việc: lưu VÀ kiểm.
_save_label = VI.get('qs.domain_save', '')
check(
    'card tên miền có hành động lưu và kiểm tra rõ ràng',
    bool(_save_label)
    and 'id="luuDomain" data-i18n="qs.domain_save">'
    + _save_label.replace('&', '&amp;')
    + '</button>'
    in INDEX
    and all(word in _save_label.lower() for word in ('lưu', 'kiểm')),
)
check(
    'card có hai link tài liệu',
    all(link in INDEX for link in ('docs/15-thuong-hieu-ten-mien.md', 'DEPLOY.md')),
)


def step_shown(number, key, sentence):
    # branding.js tự dựng số thứ tự bước rồi gọi khoá từ điển; câu chữ tiếng Việt nằm trong
    # vi.json. Kiểm cả hai phía (giao diện gọi đúng khoá, khoá chứa đúng câu) để sửa nội dung khoá
    # hay bỏ một bước khỏi giao diện đều làm test đỏ.
    return f'<b>{number}. ' in BRANDING and key in BRANDING and sentence in (VI.get(key) or '')


WIZARD_STEPS = (
    (1, 'brand.step1_title', 'tên miền'),
    (2, 'brand.step2_title', 'DNS'),
    (3, 'brand.step3_title', 'HTTPS'),
)
check(
    'wizard có ba bước và nút sao chép',
    all(step_shown(*step) for step in WIZARD_STEPS) and 'data-copy' in BRANDING,
)
hostinger_key = 'brand.step3_hostinger_title'
check(
    'wizard có nhánh Hostinger riêng',
    hostinger_key in BRANDING
    and all(w in (VI.get(hostinger_key) or '') for w in ('HTTPS', 'Hostinger'))
    and all(word in BRANDING for word in ('DOMAIN_NAME=', 'Redeploy')),
)
ENV_FIELDS = ("'deployment_target'", "'route_domain'", "'ui_can_enable_ssl'", "'requires_redeploy'")
check('backend trả metadata môi trường cho UI', all(field in MAIN for field in ENV_FIELDS))
check(
    'backend không giả vờ sửa được Traefik Hostinger',
    'Hostinger quản lý HTTPS bằng Traefik' in MAIN,
)
check(
    'compose Hostinger khai báo target và route hiện tại',
    all(
        line in HOSTINGER
        for line in ('NAOTA_DEPLOY_TARGET=hostinger', 'DOMAIN_NAME: ${DOMAIN_NAME:-localhost}')
    ),
)
check(
    'compose VPS mặc định được backend nhận là Caddy',
    'WATCHTOWER_TOKEN' in VPS and VPS.find('NAOTA_DEPLOY_TARGET: vps') < 0,
)
check(
    'tài liệu mô tả wizard mới',
    # The guide names the two buttons with their exact screen labels.
    all(f'**{VI[key]}**' in DOC for key in ('qs.domain_save', 'brand.copy_env')),
)

if failures:
    raise SystemExit(f'\nFAIL - test_domain_setup_ui: {len(failures)} lỗi')
print('\nOK - test_domain_setup_ui: tất cả pass')
