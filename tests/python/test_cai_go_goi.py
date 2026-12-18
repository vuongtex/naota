"""Cài gói từ tệp .zip: soi trước, hỏi rồi mới đặt vào kho, và gỡ thì sạch.

    python tests/run.py cai_go_goi

Không cần pytest, không chạm mạng, không đụng kho gói thật.

Một tệp zip từ người lạ là dữ liệu thù địch cho tới khi chứng minh ngược lại.
Test này canh ba nhóm việc:

1. **Luật zip.** Traversal, đường dẫn tuyệt đối, symlink, bit thực thi, zip bomb, tên nhạy cảm.
   Mỗi luật ở đây từng là lỗ thật ở đâu đó chứ không phải phòng xa. Đáng chú ý nhất là symlink:
   `zipfile` KHÔNG tự chặn, nên một member tên `plugin.py` trỏ tới `.secret_key` sẽ được mọi
   endpoint đọc tệp phục vụ lại nguyên vẹn.

2. **Luồng hai bước.** `soi()` mở tệp và kiểm nhưng KHÔNG đặt gì vào kho; `cai()` chỉ nhận khi
   người gọi đưa lại đúng `sha256` đã hiện ra. Ràng buộc đó làm cái người dùng đọc trên màn
   hình phải chính là cái được cài, không có khe nào để nội dung đổi ở giữa.

3. **Gỡ sạch.** Thư mục gói biến mất, sổ cài đặt bỏ hàng, và kết nối tạo từ connector của gói
   bị xoá THEO - để lại một hàng kết nối chết vẫn là để lại credential của nó trên đĩa."""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import asyncio
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import mcp_catalog
import pack_install
import packs

_breaks = []


def verify(label2, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label2)
    if not predicate:
        _breaks.append(label2)


MF = (
    'format: naota-pack\nspec: 1\nid: {pid}\nversion: 1.0.0\n'
    'name: {{vi: "Gói thử", en: "Test pack"}}\ncompat: {{app: ">=0.1.0"}}\n'
    'provides:\n  connectors: [connectors/demo.yaml]\n'
)
CON = (
    'id: {cid}\nname: Demo\nicon: assets/x.png\ncategory: Bán hàng\n'
    'description: Connector thử.\ntransport: http\nurl: https://vi-du.dev/mcp\n'
    'auth: {{type: apikey, fields: [{{key: api_key, label: "API key"}}]}}\n'
    'tool_meta: {{read: [demo_list]}}\ndefault_perm: full\n'
)


def archive_file_goi(pid='acme.thu', cid='acme-thu-con', boc_val='', add=None, mf=None):
    """Dựng một tệp zip trong bộ nhớ. `boc` mô phỏng lớp thư mục bọc của GitHub
    zipball."""
    second = io.BytesIO()
    tien = (boc_val + '/') if boc_val else ''
    with zipfile.ZipFile(second, 'w') as zval:
        zval.writestr(tien + 'naota-pack.yaml', mf if mf is not None else MF.format(pid=pid))
        zval.writestr(tien + 'connectors/demo.yaml', CON.format(cid=cid))
        zval.writestr(tien + 'assets/x.png', b'\x89PNG\r\n')
        for ten_val, noi_val in (add or {}).items():
            zval.writestr(
                tien + ten_val if not ten_val.startswith(('/', '..')) else ten_val, noi_val
            )
    return second.getvalue()


def lam_moi_fn() -> None:
    packs.invalidate()
    mcp_catalog._cache.update(sig=None, by_id={})


with tempfile.TemporaryDirectory() as tmp_dir:
    scratch = Path(tmp_dir)
    goc_val = (packs.PACKS_DIR, pack_install.LEDGER, pack_install.STAGING)
    packs.PACKS_DIR = scratch / 'packs'
    packs.LEDGER = pack_install.LEDGER = scratch / 'packs.json'
    pack_install.STAGING = scratch / 'packs-staging'
    packs.PACKS_DIR.mkdir()
    try:
        lam_moi_fn()
        so_goc_val = len(mcp_catalog.load())

        du_val = archive_file_goi(boc_val='repo-abc123')  # có lớp bọc, đúng như GitHub zipball
        ret = pack_install.soi(du_val, 'acme-thu.zip')
        verify('soi được tệp hợp lệ', ret['ok'] and not ret['error'])
        verify('bóc được lớp thư mục bọc ngoài của zipball', ret['id'] == 'acme.thu')
        verify('soi nêu đúng connector sắp thêm', ret['connectors'] == ['acme-thu-con'])
        verify('soi xếp bậc data cho gói không có mã', ret['tier'] == 'data')
        verify('soi trả sha256 để đối chiếu lúc cài', len(ret['sha256']) == 64)
        verify('SOI KHÔNG đặt gì vào kho', not any(packs.PACKS_DIR.iterdir()))
        verify('và catalog chưa đổi', len(mcp_catalog.load()) == so_goc_val)

        # Windows 260-character path limit: the staging wrapper is a
        # 16-character sha prefix, not the full 64, and a short or partial
        # staging_id is refused rather than matched by prefix.
        boc_val = pack_install.staging_dir(pack_install.STAGING, ret['sha256'])
        verify(
            'staging dùng tên thư mục ngắn 16 ký tự',
            boc_val.is_dir()
            and boc_val.name == ret['sha256'][:16]
            and not (pack_install.STAGING / ret['sha256']).exists(),
        )
        ngan = pack_install.cai(ret['sha256'][:16], ret['sha256'][:16])
        verify('staging_id không phải sha đầy đủ thì bị từ chối', not ngan['ok'])

        xau = pack_install.cai(ret['staging_id'], '0' * 64)
        verify('cài với dấu vân tay SAI thì bị từ chối', not xau['ok'] and 'đã đổi' in xau['error'])
        verify('và vẫn chưa đặt gì vào kho', not any(packs.PACKS_DIR.iterdir()))

        good = pack_install.cai(ret['staging_id'], ret['sha256'], enable=True)
        verify('cài với đúng dấu vân tay thì được', good['ok'])
        lam_moi_fn()
        verify('connector của gói vào catalog', len(mcp_catalog.load()) == so_goc_val + 1)
        verify('sổ cài đặt ghi lại gói', 'acme.thu' in pack_install.doc_so())
        hang = pack_install.doc_so()['acme.thu']
        verify('sổ ghi dấu vân tay đã cài', hang['sha256'] == ret['sha256'])
        verify('gói không có mã thì chữ ký mã rỗng', hang['code_digest'] == '')
        verify(
            'staging được dọn sau khi cài',
            not pack_install.staging_dir(pack_install.STAGING, ret['sha256']).exists(),
        )

        pack_install.dat_bat_tat('acme.thu', False)
        lam_moi_fn()
        verify(
            'tắt gói thì connector của nó rời khỏi catalog', len(mcp_catalog.load()) == so_goc_val
        )
        verify(
            'nhưng gói vẫn còn trong danh sách để bật lại',
            any(
                pth['id'] == 'acme.thu' and pth.get('enabled') is False for pth in packs.installed()
            ),
        )
        pack_install.dat_bat_tat('acme.thu', True)
        lam_moi_fn()
        verify('bật lại thì connector quay về', len(mcp_catalog.load()) == so_goc_val + 1)

        ke = pack_install.ke_hoach_go('acme.thu')
        verify('kế hoạch gỡ nêu đúng connector', ke['connectors'] == ['acme-thu-con'])
        verify('và nêu số kết nối bị ảnh hưởng', ke['connections'] == [])
        gen_item = asyncio.run(pack_install.go('acme.thu'))
        lam_moi_fn()
        verify(
            'gỡ xong thì catalog trở lại như cũ',
            gen_item['ok'] and len(mcp_catalog.load()) == so_goc_val,
        )
        verify('thư mục gói biến mất', not (packs.PACKS_DIR / 'acme.thu').exists())
        verify('sổ cài đặt bỏ hàng', 'acme.thu' not in pack_install.doc_so())
        verify(
            'không để lại thư mục rác trong kho',
            not [entry for entry in packs.PACKS_DIR.iterdir() if entry.name.startswith('.trash')],
        )

        r1 = pack_install.soi(archive_file_goi(), 'v1.zip')
        pack_install.cai(r1['staging_id'], r1['sha256'], enable=True)
        mf2 = MF.format(pid='acme.thu').replace('version: 1.0.0', 'version: 2.0.0')
        r2 = pack_install.soi(archive_file_goi(mf=mf2), 'v2.zip')
        verify(
            'nâng cấp chính gói mình thì KHÔNG bị báo trùng connector',
            r2['ok'] and r2['connectors'] == ['acme-thu-con'],
        )
        verify('và soi biết máy đã có bản cũ', (r2.get('da_cai') or {}).get('version') == '1.0.0')
        pack_install.cai(r2['staging_id'], r2['sha256'], enable=True)
        verify(
            'cài đè xong thì sổ ghi bản mới',
            pack_install.doc_so()['acme.thu']['version'] == '2.0.0',
        )
        verify(
            'không để lại thư mục .trash',
            not [entry for entry in packs.PACKS_DIR.iterdir() if entry.name.startswith('.trash')],
        )
        asyncio.run(pack_install.go('acme.thu'))
        lam_moi_fn()

        def archive_file_tho(cac_participant, symlink_val=None, ti_le_val=False):
            second = io.BytesIO()
            with zipfile.ZipFile(second, 'w', zipfile.ZIP_DEFLATED) as zval:
                for ten_val, noi_val in cac_participant.items():
                    zval.writestr(ten_val, noi_val)
                if symlink_val:
                    zi_val = zipfile.ZipInfo(symlink_val[0])
                    zi_val.external_attr = 0o120777 << 16  # S_IFLNK
                    zval.writestr(zi_val, symlink_val[1])
                if ti_le_val:
                    zval.writestr('phinh.txt', 'A' * (2 * 1024 * 1024))
            return second.getvalue()

        cac_ca_val = [
            (
                'leo ra ngoài bằng ..',
                archive_file_tho({'naota-pack.yaml': MF.format(pid='x'), '../../trom.txt': 'x'}),
                'leo ra ngoài',
            ),
            (
                'đường dẫn tuyệt đối',
                archive_file_tho({'naota-pack.yaml': MF.format(pid='x'), '/etc/passwd': 'x'}),
                'tuyệt đối',
            ),
            (
                'liên kết tượng trưng',
                archive_file_tho(
                    {'naota-pack.yaml': MF.format(pid='x')},
                    symlink_val=('plugin.py', '../../.secret_key'),
                ),
                'liên kết tượng trưng',
            ),
            (
                'mang theo tệp .env',
                archive_file_tho({'naota-pack.yaml': MF.format(pid='x'), '.env': 'SECRET=1'}),
                'không cho phép',
            ),
            (
                'mang theo khoá riêng',
                archive_file_tho({'naota-pack.yaml': MF.format(pid='x'), 'khoa.pem': 'x'}),
                'khoá riêng',
            ),
            ('không phải zip', b'khong phai zip', 'hợp lệ'),
        ]
        for ten_val, du_lieu_val, dau_hieu_val in cac_ca_val:
            second = pack_install.soi(du_lieu_val, 'xau.zip')
            verify(f'từ chối: {ten_val}', not second['ok'] and dau_hieu_val in second['error'])
            verify(f'   và không ghi gì vào kho: {ten_val}', not any(packs.PACKS_DIR.iterdir()))

        second = pack_install.soi(
            archive_file_tho({'naota-pack.yaml': MF.format(pid='x')}, ti_le_val=True), 'bom.zip'
        )
        verify('từ chối: tỉ lệ nén bất thường', not second['ok'] and 'tỉ lệ' in second['error'])

        second = pack_install.soi(
            archive_file_tho({f'f{idx}.txt': 'x' for idx in range(600)}), 'nhieu.zip'
        )
        verify('từ chối: quá nhiều tệp', not second['ok'] and 'quá nhiều' in second['error'])

        second = pack_install.soi(archive_file_tho({'doc.txt': 'chao'}), 'khong-manifest.zip')
        verify(
            'từ chối: trong gói không có naota-pack.yaml',
            not second['ok'] and 'naota-pack.yaml' in second['error'],
        )

        # Id không hợp lệ. Lưu ý: qua đường ZIP thì id lấy TỪ MANIFEST rồi đặt
        # tên thư mục theo nó, nên ca "id lệch tên thư mục" chỉ xảy ra với gói
        # thả tay - đã có test riêng canh chuyện đó.
        second = pack_install.soi(
            archive_file_goi(mf='format: naota-pack\nspec: 1\nid: "Có Dấu"\n'), 'id-xau.zip'
        )
        verify('từ chối id gói không hợp lệ', not second['ok'] and 'id gói' in second['error'])
        second = pack_install.soi(
            archive_file_goi(mf='format: khong-phai\nspec: 1\nid: x\n'), 'sai-format.zip'
        )
        verify('từ chối tệp không phải gói Naota', not second['ok'] and 'format' in second['error'])

        du_ma = archive_file_goi(
            pid='acme.ma',
            cid='acme-ma-con',
            add={
                'plugins/thu/plugin.py': 'def register(ctx):\n    pass\n',
                'plugins/thu/plugin.yaml': 'name: Thu\nenabled: false\n',
            },
        )
        rm = pack_install.soi(du_ma, 'co-ma.zip')
        verify('gói có tệp .py được xếp bậc code', rm['ok'] and rm['tier'] == 'code')
        verify(
            'và soi liệt kê từng tệp mã để hiện lên màn hình xác nhận',
            'plugins/thu/plugin.py' in rm['py_files'],
        )
        pack_install.cai(rm['staging_id'], rm['sha256'])
        verify(
            'gói có mã thì sổ ghi chữ ký nội dung mã',
            len(pack_install.doc_so()['acme.ma']['code_digest']) == 64,
        )
        verify(
            'cài mà không tick bật thì mặc định TẮT',
            pack_install.doc_so()['acme.ma']['enabled'] is False,
        )
        asyncio.run(pack_install.go('acme.ma'))

        ret = pack_install.soi(archive_file_goi(), 'bo-do.zip')
        verify(
            'soi mà không cài thì còn lại trong staging',
            pack_install.staging_dir(pack_install.STAGING, ret['sha256']).is_dir(),
        )
        verify('dọn staging quá hạn', pack_install.don_staging(ttl=0) >= 1)
        verify(
            'và thư mục đó biến mất',
            not pack_install.staging_dir(pack_install.STAGING, ret['sha256']).exists(),
        )
    finally:
        packs.PACKS_DIR, packs.LEDGER, pack_install.STAGING = goc_val[0], goc_val[1], goc_val[2]
        pack_install.LEDGER = goc_val[1]
        lam_moi_fn()

import plugins_host  # noqa: E402

with tempfile.TemporaryDirectory() as tmp_dir:
    goc_condition = plugins_host._STATE_PATH
    plugins_host._STATE_PATH = Path(tmp_dir) / 'plugins.json'
    plugins_host._STATE_CACHE.update(sig=None, data=None)
    try:
        entry = {xval['slug']: xval for xval in plugins_host.describe()}
        verify(
            'mọi thẻ plugin đều có trạng thái đã gỡ',
            all('removed' in xval for xval in entry.values()),
        )
        mau_val = 'tool-audit'
        verify('plugin mẫu có trong bộ đi kèm app', mau_val in entry)
        plugins_host.set_removed(mau_val, True)
        d2 = {xval['slug']: xval for xval in plugins_host.describe()}
        verify('gỡ rồi thì đánh dấu removed', d2[mau_val]['removed'] is True)
        verify('và KHÔNG còn được nạp (tool biến khỏi mọi engine)', d2[mau_val]['loaded'] is False)
        verify(
            'trạng thái ghi ở STATE_DIR, không sửa cây code',
            plugins_host._STATE_PATH.is_file()
            and 'removed' in json.loads(plugins_host._STATE_PATH.read_text(encoding='utf-8')),
        )
        verify(
            'tệp của plugin vẫn nằm nguyên trong bản cài',
            (ROOT / 'system' / 'plugins' / mau_val / 'plugin.py').is_file(),
        )
        plugins_host.set_removed(mau_val, False)
        verify(
            'cài lại được',
            {xval['slug']: xval for xval in plugins_host.describe()}[mau_val]['removed'] is False,
        )
    finally:
        plugins_host._STATE_PATH = goc_condition
        plugins_host._STATE_CACHE.update(sig=None, data=None)
        plugins_host.invalidate()

code_text = (SERVER / 'pack_install.py').read_text(encoding='utf-8')
verify(
    'chỉ nhận zip, KHÔNG tar (extractall của tar vẫn theo symlink)',
    'tarfile' not in code_text and 'import zipfile' in code_text,
)
# Soi lời GỌI, không soi chữ trong ghi chú: docstring có nhắc
# `TarFile.extractall` để giải thích vì sao không dùng, và đó chính là thứ nên
# có trong file.
verify('giải nén thủ công, không gọi extractall', '.extractall(' not in code_text)
verify('mode do mình đặt, không nghe archive', 'os.chmod(ra, 0o644)' in code_text)
verify('có chốt dấu vân tay giữa lúc xem và lúc cài', 'consent_sha256' in code_text)

code_text_r = (SERVER / 'routes' / 'packs.py').read_text(encoding='utf-8')
verify(
    'router không bao giờ import main',
    not any(
        L_val.strip().startswith(('import main', 'from main')) for L_val in code_text_r.splitlines()
    ),
)
verify(
    'mọi endpoint quản lý gói đòi phiên đăng nhập thật',
    code_text_r.count('_DEPS.co_phien(request)') >= 6,
)
verify(
    'đọc tệp tải lên theo khối, không nạp cả tệp vào RAM rồi mới kiểm',
    'await file.read(1 << 20)' in code_text_r,
)
verify('KHÔNG phục vụ SVG', '.svg' not in code_text_r)

code_text_js = (DASHBOARD / 'packs.js').read_text(encoding='utf-8')
# Chữ tiếng Việt của dashboard nằm trong từ điển i18n, giao diện chỉ gọi khoá.
# Nên mỗi khẳng định về "màn hình phải nói câu X" kiểm ĐỦ HAI VẾ: packs.js gọi
# đúng khoá, VÀ khoá đó trong vi.json mang đúng câu. Thiếu vế đầu thì gỡ hẳn
# dòng chữ khỏi giao diện vẫn xanh; thiếu vế sau thì đổi nội dung khoá thành
# câu ngược nghĩa vẫn xanh.
_VI = json.loads((DASHBOARD / 'i18n' / 'vi.json').read_text(encoding='utf-8'))
verify('màn hình xác nhận vẽ từ /packs/inspect', '/packs/inspect' in code_text_js)
# Gói có mã KHÔNG còn bắt gõ lại mã gói (chủ app bỏ bước này). Cảnh báo đỏ vẫn
# hiện, và nút bấm cài không được tự chặn vì một ô nhập đã không còn tồn tại
# trên màn hình.
verify(
    'gói có mã không còn ô gõ lại mã gói',
    'id="pkGo"' not in code_text_js and 'store.inspect.type_wrong' not in code_text_js,
)
_ic_val = code_text_js.index('getElementById("pkCai").onclick')
verify('nút Cài không còn chặn vì ô gõ mã', 'pkGo' not in code_text_js[_ic_val : _ic_val + 400])
# Mặc định của công tắc "bật ngay sau khi cài" đi theo BẬC của gói, từ khi đó:
# có mã TẮT. Người dùng nên mở tệp ra xem trước khi cho nó chạy trong máy chủ
# mình. dữ liệu BẬT. Gói chỉ-dữ-liệu không chạy gì cả; cài xong mà nó nằm im
# là một cái bẫy - vấp thật khi thử đường di trú, kết nối đang chết mà bấm cài
# gói thì không có gì xảy ra. Phép kiểm cũ soi chuỗi "checked" quanh
# `id="pkBat"`. Nó vẫn XANH sau khi ô tích đổi thành nút gạt `aria-pressed`,
# nhưng xanh vì không còn gì để tìm - một canary chết mà không ai biết. Nên
# chốt thẳng vào biểu thức quyết định.
_idx = code_text_js.index('id="pkBat"')
_obj = code_text_js[_idx - 40 : _idx + 200]
# lối vào "vừa quét QR Zalo xong, mời cài gói đi kèm" được bật sẵn công tắc
# (`tuy.batSan`), vì người dùng vừa tự tay đấu đúng dịch vụ đó. Mọi lối vào
# khác vẫn theo bậc. Hành vi chạy thật nằm ở tests/js/test_cai_goi_di_kem.js.
verify(
    'CANARY: gói CÓ MÃ thì công tắc mặc định tắt (trừ khi lối vào xin bật sẵn)',
    'const batSan = !coMa || !!tuy.batSan;' in code_text_js
    and '(batSan ? "true" : "false")' in _obj,
)
verify(
    'nói thẳng gói chạy mã thật, không làm mềm',
    'store.inspect.code.title' in code_text_js
    and 'chạy Python thật' in _VI.get('store.inspect.code.title', '')
    and 'máy chủ Naota' in _VI.get('store.inspect.code.title', ''),
)

code_text_c = (DASHBOARD / 'console.js').read_text(encoding='utf-8')
verify('trang Gói đăng ký trong rail', '"packs"' in code_text_c and 'NaotaPacks' in code_text_c)
for handle in ('vi', 'en'):
    entry = json.loads((DASHBOARD / 'i18n' / f'{handle}.json').read_text(encoding='utf-8'))
    verify(f'từ điển {handle} có nhãn trang Gói', bool(entry.get('page.packs.label')))

verify(
    'hai thư mục plugin rỗng đã dọn',
    not (ROOT / 'system' / 'plugins' / 'zalo-rule').exists()
    and not (ROOT / 'system' / 'plugins' / 'zalo-send').exists(),
)

for handle in ('.gitignore', '.dockerignore'):
    tmv = (ROOT / handle).read_text(encoding='utf-8')
    verify(
        f'{handle} bỏ qua sổ gói và staging',
        'server/packs.json' in tmv and 'server/packs-staging/' in tmv,
    )

if _breaks:
    print(f'\nFAIL - test_cai_go_goi: {len(_breaks)} lỗi: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_cai_go_goi: tất cả pass')
