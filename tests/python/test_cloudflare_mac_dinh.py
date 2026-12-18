"""Cloudflare là kết nối dựng sẵn của Naota, đi đôi với GitHub.

    python tests/run.py cloudflare_mac_dinh

Trước đây Cloudflare chỉ có trong Naota Store (gói `naota.cloudflare`, rồi
`naota.cloudflare-oauth` cho đường đăng nhập web). Giờ cả hai cách nằm trong
`system/mcp-catalog.json`, gom một thẻ nhóm.

Test canh ba điều:
1. Lõi có đủ hai cách (dán token và đăng nhập OAuth), cùng nhóm, công cụ `execute` vẫn ở nhóm
   nguy hiểm, mặc định Chỉ đọc.
2. Máy đã cài gói Cloudflare từ kho trước bản này không bị báo lỗi đỏ "id đã có trong kho": gói
   được lõi khai `thay_goi` thì id đó im lặng nhường cho lõi, kết nối cũ chạy tiếp theo bản lõi.
3. Lối nhường đó KHÔNG mở cho gói khác: một gói lạ khai id `cloudflare` vẫn bị từ chối như cũ.

Không cần pytest, không chạm mạng, không đụng `STATE_DIR/packs` thật."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile
from pathlib import Path

import mcp_catalog
import packs

_breaks = []


def verify(label2, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label2)
    if not predicate:
        _breaks.append(label2)


MANIFEST = """format: naota-pack
spec: 1
id: {pid}
version: 1.0.1
name: {{vi: "Cloudflare"}}
compat: {{app: ">=0.1.0"}}
provides:
  connectors: [connectors/c.json]
"""

adapter_link = """{{"id": "{cid}", "name": "Cloudflare", "transport": "http", "url": "https://vi-du.dev/mcp",
 "auth": {{"type": "apikey", "fields": [{{"key": "api_token", "label": "API token"}}]}}}}
"""


def lam_goi_fn(goc_val, pid, cid) -> None:
    entry = goc_val / pid
    (entry / 'connectors').mkdir(parents=True, exist_ok=True)
    (entry / 'naota-pack.yaml').write_text(MANIFEST.format(pid=pid), encoding='utf-8')
    (entry / 'connectors' / 'c.json').write_text(adapter_link.format(cid=cid), encoding='utf-8')


def lam_moi_fn() -> None:
    packs.invalidate()
    mcp_catalog._cache.update(sig=None, by_id={})


goc_val = mcp_catalog.tat_ca()
tk_val, oauth_obj = goc_val.get('cloudflare') or {}, goc_val.get('cloudflare-oauth') or {}
verify(
    'lõi có connector cloudflare (dán API token)',
    (tk_val.get('auth') or {}).get('type') == 'apikey',
)
verify(
    'lõi có connector cloudflare-oauth (đăng nhập web)',
    (oauth_obj.get('auth') or {}).get('type') == 'oauth',
)
verify(
    'đường OAuth tự đăng ký (không khai authorize_url, không bắt dán client id)',
    not (oauth_obj.get('auth') or {}).get('authorize_url')
    and not (oauth_obj.get('auth') or {}).get('fields'),
)
verify(
    'hai cách cùng một máy chủ MCP chính chủ',
    tk_val.get('url') == oauth_obj.get('url') == 'https://mcp.cloudflare.com/mcp',
)
verify(
    'hai cách gom chung nhóm cloudflare',
    tk_val.get('group') == oauth_obj.get('group') == 'cloudflare',
)
for ch2 in (tk_val, oauth_obj):
    cid = ch2.get('id')
    verify(
        f'{cid}: execute ở nhóm danger',
        'execute' in ((ch2.get('tool_meta') or {}).get('danger') or []),
    )
    verify(f'{cid}: mặc định Chỉ đọc', ch2.get('default_perm') == 'readonly')
    verify(f'{cid}: có group_line', bool(ch2.get('group_line')))
    verify(
        f'{cid}: logo nằm trong app',
        ch2.get('icon') == '/static/logos/cloudflare.jpg'
        and (ROOT / 'dashboard' / 'logos' / 'cloudflare.jpg').is_file(),
    )
verify(
    'lõi khai đúng gói mình thay',
    tk_val.get('thay_goi') == ['naota.cloudflare']
    and oauth_obj.get('thay_goi') == ['naota.cloudflare-oauth'],
)

with tempfile.TemporaryDirectory() as tmp_dir:
    kho_val = Path(tmp_dir) / 'packs'
    kho_val.mkdir()
    goc_folder_path, packs.PACKS_DIR = packs.PACKS_DIR, kho_val
    goc_env_val = os.environ.pop('NAOTA_DISABLE_PACKS', None)
    try:
        lam_goi_fn(kho_val, 'naota.cloudflare', 'cloudflare')
        lam_goi_fn(kho_val, 'naota.cloudflare-oauth', 'cloudflare-oauth')
        lam_goi_fn(kho_val, 'acme.gian', 'cloudflare')
        lam_moi_fn()
        ds_val = {pth['id']: pth for pth in packs.installed()}
        for pid, cid in (
            ('naota.cloudflare', 'cloudflare'),
            ('naota.cloudflare-oauth', 'cloudflare-oauth'),
        ):
            pth = ds_val.get(pid) or {}
            verify(
                f'{pid} đã cài từ trước: không báo lỗi đỏ', pth.get('ok') and not pth.get('error')
            )
            verify(f'{pid}: không góp connector trùng', pth.get('connectors') == [])
            verify(f'{pid}: ghi nhận id đã có sẵn trong lõi', pth.get('built_in') == [cid])
        gian = ds_val.get('acme.gian') or {}
        verify(
            'gói lạ khai id cloudflare vẫn bị từ chối',
            gian.get('connectors') == [] and 'đã có trong kho' in (gian.get('error') or ''),
        )
        con = mcp_catalog.get('cloudflare') or {}
        verify(
            'connector cloudflare đang chạy là bản của lõi, không phải của gói',
            bool(con)
            and not con.get('_pack')
            and con.get('url') == 'https://mcp.cloudflare.com/mcp',
        )
        pub = {ch2['id']: ch2 for ch2 in mcp_catalog.public_catalog()}
        verify('trang Kết nối thấy cả hai cách', {'cloudflare', 'cloudflare-oauth'} <= set(pub))
    finally:
        packs.PACKS_DIR = goc_folder_path
        if goc_env_val is not None:
            os.environ['NAOTA_DISABLE_PACKS'] = goc_env_val
        lam_moi_fn()

if _breaks:
    print(f'\nFAIL - test_cloudflare_mac_dinh: {len(_breaks)} lỗi: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_cloudflare_mac_dinh: tất cả pass')
