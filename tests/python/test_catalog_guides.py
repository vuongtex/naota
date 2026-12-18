"""Lint cách TRÌNH BÀY hướng dẫn connector trong system/mcp-catalog.json. Chạy tay
/ CI:

    python tests/run.py catalog_guides

Không cần pytest, không chạm mạng.

Vì sao có file này: guide được render vào <div class="conn-guide"> với CSS
`white-space: pre-line`, nghĩa là xuống dòng trong JSON hiện đúng thành xuống
dòng trên giao diện. Trước đây cả 23 guide đều là MỘT đoạn chạy dài không ngắt,
đọc trên modal hẹp rất mệt và các bước (1)(2)(3) chen ngang giữa dòng. Test này
giữ cho lỗi đó không quay lại.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import json, os, re, sys
from pathlib import Path

directory_list = ROOT / 'system' / 'mcp-catalog.json'

length_CAN_XUONG_DONG = 200
DAI_TOI_DA_MOI_DONG_val = 200

_breaks = list()


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


content_data = json.loads(directory_list.read_text(encoding='utf-8'))
connectors_val = content_data['connectors']
verify(f'đọc được catalog ({len(connectors_val)} connector)', len(connectors_val) > 0)

# == cấm em dash / en dash ở MỌI chuỗi hiển thị cho user ==
unparsed = directory_list.read_text(encoding='utf-8')
verify('cả file không có em dash (U+2014)', '\u2014' not in unparsed)
verify('cả file không có en dash (U+2013)', '–' not in unparsed)

# == trình bày guide ==
thieu_xuong_dong_val = list()
dong_qua_dai_val = list()
buoc_khong_dau_dong_val = list()
manual_rong = list()

for ch2 in connectors_val:
    cid_val = ch2['id']
    manual = (ch2.get('auth') or {}).get('guide') or ''
    if not manual.strip():
        manual_rong.append(cid_val)
        continue

    if len(manual) > length_CAN_XUONG_DONG and '\n' not in manual:
        thieu_xuong_dong_val.append(f'{cid_val}({len(manual)} ký tự, 0 xuống dòng)')

    for text_line in manual.split('\n'):
        if len(text_line) > DAI_TOI_DA_MOI_DONG_val:
            dong_qua_dai_val.append(f'{cid_val}({len(text_line)} ký tự)')
            break

    # Bước đánh số phải MỞ ĐẦU một dòng, không chen ngang giữa câu. Bỏ qua
    # "1." đứng sau chữ số (vd "1.40", "2.3.110") và mốc thời gian.
    for mat in re.finditer(r'(?<![\d,.])(\(\d\)|\b\d\.)\s', manual):
        truoc = manual[: mat.start()]
        dau_dong_val = (not truoc) or truoc.endswith('\n')
        if not dau_dong_val:
            buoc_khong_dau_dong_val.append(
                f'{cid_val}(…{manual[max(0, mat.start() - 25):mat.end() + 12]!r})'
            )
            break

verify(
    'mọi guide dài đều có xuống dòng: ' + (', '.join(thieu_xuong_dong_val) or 'đạt'),
    not thieu_xuong_dong_val,
)
verify('không dòng nào quá dài: ' + (', '.join(dong_qua_dai_val) or 'đạt'), not dong_qua_dai_val)
verify(
    'bước đánh số luôn mở đầu một dòng: ' + (', '.join(buoc_khong_dau_dong_val) or 'đạt'),
    not buoc_khong_dau_dong_val,
)
verify('mọi connector đều có guide: ' + (', '.join(manual_rong) or 'đạt'), not manual_rong)

# == Step hứa ô địa chỉ/tên miền bên dưới thì PHẢI khai copy để dashboard render ô đó ==
# Lỗi thật đã xảy ra: step Facebook viết "dán địa chỉ https bên dưới vào ô
# này" nhưng quên "copy": "redirect", nên khách trên VPS không có gì để copy,
# tự đoán path callback rồi bị Facebook chặn "URL bị chặn". Text hứa hộp copy
# mà không khai copy là bug. Trigger: nhắc nút 'Sao chép', hoặc bảo dán/thêm
# MỘT ĐỊA CHỈ/TÊN MIỀN (thứ chỉ UI sinh ra được). "dán vào hai ô bên dưới"
# (form App ID/Secret) không dính vì không phải địa chỉ. Giá trị copy hợp lệ
# khớp với stepsHtml() trong console.js: redirect | domain.
clone_HOP_LE = {'redirect', 'domain'}
HUA_O_clone = re.compile(r'Sao chép|(?:dán|thêm)\s+(?:địa chỉ|tên miền)')
hua_ma_khong_co_val = list()
clone_la = list()
for ch2 in connectors_val:
    for idx, text_s in enumerate((ch2.get('auth') or {}).get('steps') or []):
        cp_val = text_s.get('copy', '')
        if HUA_O_clone.search(text_s.get('text', '')) and not cp_val:
            hua_ma_khong_co_val.append(f"{ch2['id']}[bước {idx}]")
        if cp_val and cp_val not in clone_HOP_LE:
            clone_la.append(f"{ch2['id']}[bước {idx}]={cp_val!r}")
verify(
    'step hứa ô địa chỉ/tên miền đều khai copy: ' + (', '.join(hua_ma_khong_co_val) or 'đạt'),
    not hua_ma_khong_co_val,
)
verify('giá trị copy nằm trong bộ dashboard hiểu: ' + (', '.join(clone_la) or 'đạt'), not clone_la)

# == CSS phải thật sự tôn trọng xuống dòng, nếu không guide nhiều dòng là vô nghĩa ==
css = (ROOT / 'dashboard' / 'console.css').read_text(encoding='utf-8')
khoi = ''
for idx, text_line in enumerate(css.split('\n')):
    if text_line.strip().startswith('.conn-guide'):
        khoi = '\n'.join(css.split('\n')[idx : idx + 4])
        break
verify('CSS .conn-guide giữ xuống dòng (white-space: pre-line)', 'pre-line' in khoi)
verify(
    'CSS .conn-guide bẻ được chuỗi dài không khoảng trắng (overflow-wrap)',
    'overflow-wrap' in khoi or 'word-break' in khoi,
)

# == CANARY: chứng minh luật 'bước phải đầu dòng' thật sự bắt được, không phải luôn-xanh ==
_xau = 'Làm 1 lần: (1) mở trang (2) lấy key.'
_bat_duoc_val = False
for mat in re.finditer(r'(?<![\d,.])(\(\d\)|\b\d\.)\s', _xau):
    truoc = _xau[: mat.start()]
    if truoc and not truoc.endswith('\n'):
        _bat_duoc_val = True
        break
verify(
    "CANARY: chuỗi kiểu cũ 'Làm 1 lần: (1) ... (2) ...' PHẢI bị luật bắt "
    '-> tức luật có quyền lực thật',
    _bat_duoc_val,
)

if _breaks:
    print(f'\nFAIL - test_catalog_guides: {len(_breaks)} lỗi: {_breaks}')
    raise SystemExit(1)
print('\nOK - test_catalog_guides: tất cả pass')
