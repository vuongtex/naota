"""Cloudflare là kết nối dựng sẵn của Naota, đi đôi với GitHub.

    python tests/run.py cloudflare_mac_dinh

Trước đây Cloudflare chỉ có trong Naota Store (gói `naota.cloudflare`, rồi
`naota.cloudflare-oauth` cho đường đăng nhập web). Giờ cả hai cách nằm trong
`system/mcp-catalog.json`, gom một thẻ nhóm.

Test canh ba điều:
1. Lõi có đủ hai cách (dán token và đăng nhập OAuth), cùng nhóm, công cụ
   `execute` vẫn ở nhóm nguy hiểm, mặc định Chỉ đọc.
2. Máy đã cài gói Cloudflare từ kho trước bản này không bị báo lỗi đỏ "id đã có
   trong kho": gói được lõi khai `thay_goi` thì id đó im lặng nhường cho lõi,
   kết nối cũ chạy tiếp theo bản lõi.
3. Lối nhường đó KHÔNG mở cho gói khác: một gói lạ khai id `cloudflare` vẫn bị
   từ chối như cũ.

Không cần pytest, không chạm mạng, không đụng `STATE_DIR/packs` thật.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

import mcp_catalog
import packs

_fails = []


def check(name, cond) -> None:
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


MANIFEST = """format: naota-pack
spec: 1
id: {pid}
version: 1.0.1
name: {{vi: "Cloudflare"}}
compat: {{app: ">=0.1.0"}}
provides:
  connectors: [connectors/c.json]
"""

CONNECTOR = """{{"id": "{cid}", "name": "Cloudflare", "transport": "http", "url": "https://vi-du.dev/mcp",
 "auth": {{"type": "apikey", "fields": [{{"key": "api_token", "label": "API token"}}]}}}}
"""


def lam_goi(goc, pid, cid) -> None:
    pack_dir = goc / pid
    (pack_dir / 'connectors').mkdir(parents=True, exist_ok=True)
    (pack_dir / 'naota-pack.yaml').write_text(MANIFEST.format(pid=pid), encoding='utf-8')
    (pack_dir / 'connectors' / 'c.json').write_text(CONNECTOR.format(cid=cid), encoding='utf-8')


def lam_moi() -> None:
    packs.invalidate()
    mcp_catalog._cache.update(sig=None, by_id={})


goc = mcp_catalog.tat_ca()
token_row, oauth_row = goc.get('cloudflare') or {}, goc.get('cloudflare-oauth') or {}
check(
    'lõi có connector cloudflare (dán API token)',
    (token_row.get('auth') or {}).get('type') == 'apikey',
)
check(
    'lõi có connector cloudflare-oauth (đăng nhập web)',
    (oauth_row.get('auth') or {}).get('type') == 'oauth',
)
check(
    'đường OAuth tự đăng ký (không khai authorize_url, không bắt dán client id)',
    not (oauth_row.get('auth') or {}).get('authorize_url')
    and not (oauth_row.get('auth') or {}).get('fields'),
)
check(
    'hai cách cùng một máy chủ MCP chính chủ',
    token_row.get('url') == oauth_row.get('url') == 'https://mcp.cloudflare.com/mcp',
)
check(
    'hai cách gom chung nhóm cloudflare',
    token_row.get('group') == oauth_row.get('group') == 'cloudflare',
)
for row in (token_row, oauth_row):
    cid = row.get('id')
    check(
        f'{cid}: execute ở nhóm danger',
        'execute' in ((row.get('tool_meta') or {}).get('danger') or []),
    )
    check(f'{cid}: mặc định Chỉ đọc', row.get('default_perm') == 'readonly')
    check(f'{cid}: có group_line', bool(row.get('group_line')))
    check(
        f'{cid}: logo nằm trong app',
        row.get('icon') == '/static/logos/cloudflare.jpg'
        and (ROOT / 'dashboard' / 'logos' / 'cloudflare.jpg').is_file(),
    )
check(
    'lõi khai đúng gói mình thay',
    token_row.get('thay_goi') == ['naota.cloudflare']
    and oauth_row.get('thay_goi') == ['naota.cloudflare-oauth'],
)

with tempfile.TemporaryDirectory() as work_dir:
    kho = Path(work_dir) / 'packs'
    kho.mkdir()
    goc_dir, packs.PACKS_DIR = packs.PACKS_DIR, kho
    goc_env = os.environ.pop('NAOTA_DISABLE_PACKS', None)
    try:
        lam_goi(kho, 'naota.cloudflare', 'cloudflare')
        lam_goi(kho, 'naota.cloudflare-oauth', 'cloudflare-oauth')
        lam_goi(kho, 'acme.gian', 'cloudflare')
        lam_moi()
        by_id = {pack['id']: pack for pack in packs.installed()}
        for pid, cid in (
            ('naota.cloudflare', 'cloudflare'),
            ('naota.cloudflare-oauth', 'cloudflare-oauth'),
        ):
            pack = by_id.get(pid) or {}
            check(
                f'{pid} đã cài từ trước: không báo lỗi đỏ', pack.get('ok') and not pack.get('error')
            )
            check(f'{pid}: không góp connector trùng', pack.get('connectors') == [])
            check(f'{pid}: ghi nhận id đã có sẵn trong lõi', pack.get('built_in') == [cid])
        gian = by_id.get('acme.gian') or {}
        check(
            'gói lạ khai id cloudflare vẫn bị từ chối',
            gian.get('connectors') == [] and 'đã có trong kho' in (gian.get('error') or ''),
        )
        con = mcp_catalog.get('cloudflare') or {}
        check(
            'connector cloudflare đang chạy là bản của lõi, không phải của gói',
            bool(con)
            and not con.get('_pack')
            and con.get('url') == 'https://mcp.cloudflare.com/mcp',
        )
        pub = {row['id']: row for row in mcp_catalog.public_catalog()}
        check('trang Kết nối thấy cả hai cách', {'cloudflare', 'cloudflare-oauth'} <= set(pub))
    finally:
        packs.PACKS_DIR = goc_dir
        if goc_env is not None:
            os.environ['NAOTA_DISABLE_PACKS'] = goc_env
        lam_moi()

if _fails:
    print(f'\nFAIL - test_cloudflare_mac_dinh: {len(_fails)} lỗi: {_fails}')
    sys.exit(1)
print('\nOK - test_cloudflare_mac_dinh: tất cả pass')
