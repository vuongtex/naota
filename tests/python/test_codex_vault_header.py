"""Hồi quy: header X-Naota-Vault mà Naota gắn cho Codex phải THẬT SỰ tới được
hub.

Sự cố: dashboard đang ở brain "My Second Brain", lệnh xem trước đơn TTS lại chạy
trên brain "Minh Thư Trần". Kết nối không có lỗi gì (mcp_store là toàn cục). Hub
không nhận được brain nên đoán theo "phiên cập nhật gần nhất" của CẢ MÁY, và
phiên đó thuộc brain khác.

Vì sao header không tới, đọc thẳng từ mã nguồn Codex:
  - `-c key=value`: khoá được tách bằng `path.split('.')` và giữ NGUYÊN dấu nháy
    (codex-rs/config/src/overrides.rs, apply_toml_override). Khoá cũ
    `mcp_servers.naota.http_headers."X-Naota-Vault"` cho ra header tên `"X-Naota-Vault"`.
  - rmcp-client dựng header bằng `HeaderName::from_bytes` và `HeaderValue::from_str`; tên có
    dấu nháy hay giá trị ngoài ASCII đều bị BỎ QUA kèm một dòng warn
    (codex-rs/rmcp-client/src/utils.rs, build_default_headers).

Phép thử này mô phỏng đúng hai bước đó thay vì chỉ kiểm chuỗi override có mặt
trong argv, vì phép kiểm cũ (`test_tool_reliability`) vẫn XANH suốt thời gian
header không hề tới hub.

    python tests/run.py codex_vault_header"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import re
import sys
import tempfile
from pathlib import Path

_scratch = Path(tempfile.mkdtemp(prefix='naota-codex-vault-'))
os.environ.setdefault('NAOTA_STATE_DIR', str(_scratch / 'state'))
os.environ.setdefault('NAOTA_SESSIONS_DB', str(_scratch / 'conversations.db'))
os.environ.setdefault('BRAINS_DIR', str(_scratch / 'brains'))
(_scratch / 'state').mkdir(parents=True, exist_ok=True)

import mcp_hub  # noqa: E402

breaks = []


def verify(label, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (f'  [{add}]' if add and not predicate else '')
    )
    if not predicate:
        breaks.append(label)


_credential = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")


def codex_doc_replace(replace2):
    """Làm y như Codex: tách ở dấu '=' đầu tiên, khoá tách theo '.', giá trị là
    chuỗi TOML."""
    khoa, gia_tri_val = replace2.split('=', 1)
    duong_val = khoa.strip().split('.')
    gia_tri_val = gia_tri_val.strip()
    if gia_tri_val.startswith('"') and gia_tri_val.endswith('"'):
        gia_tri_val = gia_tri_val[1:-1].replace('\\"', '"').replace('\\\\', '\\')
    return duong_val, gia_tri_val


def heading_toi_duoc_center(replace2):
    """(tên, giá trị) nếu rmcp-client chịu gửi header này, None nếu nó bị bỏ
    qua."""
    duong_val, gia_tri_val = codex_doc_replace(replace2)
    if duong_val[:3] != ['mcp_servers', 'naota', 'http_headers'] or len(duong_val) != 4:
        return None
    ten_val = duong_val[3]
    if not _credential.match(ten_val) or not gia_tri_val.isascii():
        return None
    return ten_val, gia_tri_val


brains = _scratch / 'brains'
co_dau_val = brains / 'Minh Thư Trần'
khong_dau_val = brains / 'My Second Brain'
for second in (co_dau_val, khong_dau_val):
    second.mkdir(parents=True, exist_ok=True)

# == 1. Khoá cũ có dấu nháy thì header chết, khoá mới thì sống ==
cu = 'mcp_servers.naota.http_headers."X-Naota-Vault"="/x"'
verify(
    'CANARY: khoá có dấu nháy bị Codex đọc thành tên header không hợp lệ',
    heading_toi_duoc_center(cu) is None,
)
for second in (khong_dau_val, co_dau_val):
    ov_val = mcp_hub.codex_vault_override(str(second))
    hdr = heading_toi_duoc_center(ov_val)
    verify(f"header brain '{second.name}' tới được hub", hdr is not None, ov_val)
    if hdr:
        verify(f'tên header đúng X-Naota-Vault ({second.name})', hdr[0] == 'X-Naota-Vault', hdr[0])
        top_dir, nguon_val, hong_val = mcp_hub.resolve_vault(hdr[1])
        verify(
            f"hub đọc ra ĐÚNG brain '{second.name}' từ header",
            top_dir
            and Path(top_dir).resolve() == second.resolve()
            and nguon_val == 'header'
            and not hong_val,
            (top_dir, nguon_val, hong_val),
        )

# == 2. Hub vẫn đọc được mọi dạng cũ ==
top_dir, nguon_val, _ = mcp_hub.resolve_vault(str(co_dau_val))
verify('đường dẫn có dấu gửi nguyên văn vẫn dùng được', nguon_val == 'header')
thoi_val = str(co_dau_val).encode('utf-8').decode('latin-1')  # cách Starlette giải byte UTF-8 thô
top_dir, nguon_val, _ = mcp_hub.resolve_vault(thoi_val)
verify(
    'byte UTF-8 thô bị giải thành latin-1 vẫn đọc ra đúng brain',
    nguon_val == 'header' and Path(top_dir).resolve() == co_dau_val.resolve(),
    (top_dir, nguon_val),
)

# == 3. Đổi brain qua lại trên CÙNG một CodexCLI thì chỉ còn đúng brain hiện tại ==
additional = ['model_reasoning_effort=high', 'mcp_servers.naota.http_headers."X-Naota-Vault"="/cu"']
for second in (khong_dau_val, co_dau_val, khong_dau_val):
    mcp_hub.dat_codex_vault(additional, str(second))
archive = [xval for xval in additional if 'X-Naota-Vault' in xval]
verify('đổi brain A -> B -> A chỉ còn MỘT override brain', len(archive) == 1, archive)
verify(
    'override còn lại là brain hiện tại (A)',
    archive
    and mcp_hub.resolve_vault(heading_toi_duoc_center(archive[0])[1])[0]
    == str(khong_dau_val.resolve()),
    archive,
)
verify('không đụng các override khác', 'model_reasoning_effort=high' in additional)
mcp_hub.dat_codex_vault(additional, None)
verify(
    'không có brain thì bỏ override brain, không để lại brain cũ',
    not any('X-Naota-Vault' in xval for xval in additional),
    additional,
)

print(('ĐỎ: ' + str(len(breaks))) if breaks else 'XANH: tất cả đều qua')
raise SystemExit(1 if breaks else 0)
