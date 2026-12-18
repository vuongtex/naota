"""Hợp đồng deploy: form Environment chỉ hiện biến người cài cần dùng.

Chạy: python tests/run.py deploy_environment"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
from pathlib import Path
import re
import sys

import yaml


FAIL_val = []


def verify(caption, good) -> None:
    print(('PASS' if good else 'FAIL') + ': ' + caption)
    if not good:
        FAIL_val.append(caption)


def compose_fn(label2):
    return yaml.safe_load((ROOT / label2).read_text(encoding='utf-8'))


hostinger = compose_fn('docker-compose.hostinger.yml')['services']['naota']
hostinger_env_val = set((hostinger.get('environment') or {}).keys())
# WATCHTOWER_TOKEN nằm trong khối này (app cần đọc để gọi Watchtower) nhưng
# ĐÓNG CỨNG chứ không lấy từ `${...}`, nên nó KHÔNG đẻ thêm ô nhập trong
# Docker Manager. Đó là chỗ phân biệt quan trọng của cả file test này: cái tốn
# chỗ của người cài là `${...}`, không phải khoá env.
verify(
    'Hostinger chỉ hiện ba trường nhập có ý nghĩa',
    hostinger_env_val
    == {'DOMAIN_NAME', 'NAOTA_ADMIN_USER', 'NAOTA_ADMIN_PASSWORD', 'WATCHTOWER_TOKEN'},
)
verify(
    'CANARY: token Watchtower đóng cứng, không thành một ô nhập nữa',
    '${WATCHTOWER_TOKEN' not in (ROOT / 'docker-compose.hostinger.yml').read_text(encoding='utf-8'),
)
verify(
    'biến target Hostinger được giấu khỏi form Environment',
    'NAOTA_DEPLOY_TARGET=hostinger' in ' '.join(hostinger.get('command') or []),
)

internal_val = {
    'NAOTA_HOST',
    'NAOTA_PORT',
    'NAOTA_REQUIRE_LOGIN',
    'NAOTA_STATE_DIR',
    'BRAIN_PATH',
    'BRAINS_DIR',
    'OBSIDIAN_VAULT_PATH',
    'CLAUDE_CWD',
    'NAOTA_DEPLOY_TARGET',
}
verify('Hostinger không lộ biến kỹ thuật', not (hostinger_env_val & internal_val))
verify(
    'Hostinger không tạo thêm trường COMPOSE_PROJECT_NAME',
    '${COMPOSE_PROJECT_NAME'
    not in (ROOT / 'docker-compose.hostinger.yml').read_text(encoding='utf-8'),
)
hostinger_code_text = (ROOT / 'docker-compose.hostinger.yml').read_text(encoding='utf-8')
hostinger_vars = set(re.findall(r'\$\{([A-Z0-9_]+)', hostinger_code_text))
# Có thêm HAI núm deploy để cài được nhiều bản Naota trên cùng một VPS:
# NAOTA_NAME (tên container + tên router/service Traefik) và NAOTA_HOST_PORT
# (cổng máy chủ). Chúng KHÔNG phải biến của app - app không đọc chúng - nên
# không nằm trong khối `environment`, nhưng Docker Manager vẫn hiện thành ô
# nhập vì có `${...}` trong file. Đây là đánh đổi có chủ ý và là mức tối
# thiểu: cả hai thứ này Traefik/Docker định danh theo phạm vi TOÀN MÁY, nên
# không có cách nào suy chúng ra từ ba trường cũ. Bù lại cả hai đều có mặc
# định, nên người cài bản ĐẦU TIÊN vẫn bỏ trống cả hai và mọi thứ y như trước.
deploy_dials = {'NAOTA_NAME', 'NAOTA_HOST_PORT'}
# Núm thứ ba, thêm cùng lúc với service watchtower: NAOTA_AUTO_UPDATE. Nó nằm
# trong khối environment của WATCHTOWER chứ không phải của app, nên không có
# trong `hostinger_env`. Vì sao nó xứng đáng một ô nhập, trong khi token thì
# không: đây là một LỰA CHỌN thật của người cài (để Naota tự khởi động lại khi
# có bản mới, hay tự bấm nút), đúng loại với ba trường kia. Token thì không ai
# cần đổi nên đã đóng cứng. Giữ nguyên tinh thần cũ: mỗi ô phải kiếm được chỗ
# của nó, không phải cứ tiện tay là thêm.
refresh_dials = {'NAOTA_AUTO_UPDATE'}
verify(
    'Hostinger chỉ tham chiếu ba biến nhập liệu + hai núm cài nhiều bản + núm tự cập nhật',
    hostinger_vars == (hostinger_env_val - {'WATCHTOWER_TOKEN'}) | deploy_dials | refresh_dials,
)
verify(
    'NAOTA_AUTO_UPDATE có mặc định TẮT → bỏ trống là hành vi cũ, không ai bị tự restart bất ngờ',
    '${NAOTA_AUTO_UPDATE:-false}' in hostinger_code_text,
)
for knob, apple_dinh in (('NAOTA_NAME', 'naota'), ('NAOTA_HOST_PORT', '7777')):
    verify(
        f'{knob} có mặc định ({apple_dinh}) → cài bản đầu bỏ trống vẫn chạy y như trước',
        f'${{{knob}:-{apple_dinh}}}' in hostinger_code_text,
    )

vps = compose_fn('docker-compose.yml')['services']['naota']
vps_env = set((vps.get('environment') or {}).keys())
# Trước đây khối này CHỈ có WATCHTOWER_TOKEN, và hệ quả là người deploy bằng
# compose thường không có đường nào đặt sẵn admin: họ luôn phải `docker
# compose logs naota` đọc MÃ THIẾT LẬP rồi dán vào trình duyệt. Hai biến admin
# là ĐẦU VÀO CỦA NGƯỜI DÙNG, cùng loại với ba trường của Hostinger, không phải
# mặc định kỹ thuật của image - nên chúng thuộc về đây.
verify(
    'VPS production giữ token Watchtower + hai trường tài khoản quản trị',
    vps_env == {'WATCHTOWER_TOKEN', 'NAOTA_ADMIN_USER', 'NAOTA_ADMIN_PASSWORD'},
)
verify('VPS production vẫn không lặp lại biến kỹ thuật của image', not (vps_env & internal_val))
verify(
    'và hai trường admin đọc từ .env cạnh compose, có mặc định rỗng',
    '${NAOTA_ADMIN_USER:-}' in (ROOT / 'docker-compose.yml').read_text(encoding='utf-8')
    and '${NAOTA_ADMIN_PASSWORD:-}' in (ROOT / 'docker-compose.yml').read_text(encoding='utf-8'),
)

build = compose_fn('docker-compose.build.yml')['services']['naota']
verify('compose build không lặp mặc định Docker image', not build.get('environment'))

dockerfile = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
for field in (
    'NAOTA_HOST=0.0.0.0',
    'NAOTA_PORT=7777',
    'NAOTA_STATE_DIR=/data/state',
    'BRAINS_DIR=/brains',
    'OBSIDIAN_VAULT_PATH=/data/vault',
    'CLAUDE_CWD=/app',
):
    verify('Docker image vẫn có mặc định ' + field, field in dockerfile)

docs = '\n'.join(
    (ROOT / label2).read_text(encoding='utf-8')
    for label2 in ('docs/i18n/vi/README.md', 'DEPLOY.md', 'docs/16-cau-hinh-env.md')
)
verify(
    'tài liệu nói rõ ba trường Hostinger',
    all(
        key_name in docs for key_name in ('DOMAIN_NAME', 'NAOTA_ADMIN_USER', 'NAOTA_ADMIN_PASSWORD')
    )
    and 'chỉ còn 3 trường' in docs,
)

if FAIL_val:
    print('\nFAILED:', ', '.join(FAIL_val))
    raise SystemExit(1)
print('\nOK - test_deploy_environment: tất cả pass')
