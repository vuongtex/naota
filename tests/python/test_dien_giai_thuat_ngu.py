"""Bong bóng hiện đúng thuật ngữ tiếng Anh; bộ não chính không giải thích chuyện
nghe nhầm.

    python tests/run.py dien_giai_thuat_ngu

Vì sao file này tồn tại: khi nói "tìm hiểu cho anh Workers for Platforms của
Cloudflare" và "KV của Cloudflare"; máy nghe chép "Quốc cơ ford plat form của
clap Play", "cave". Bộ não giọng viết lại đúng ở dòng NAOTA_NGHE nhưng rào
voice_brain.safe_transcript_rewrite chặn (cụm 5 tiếng vượt trần 4; "KV" quá
ngắn; so mặt chữ tiếng Anh với tiếng Việt), lượt quay về câu gốc, bộ não chính
trả lời mở đầu "Em hiểu 'cave' là KV..." còn bong bóng vẫn chữ sai. Yêu cầu: có
bộ định tuyến điền đúng ngữ cảnh vào khung chat, không cần giải thích. Rào vẫn
phải chặn mọi chỗ sửa đổi nghĩa như trước."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-diengiai-'))

import voice_brain as vb  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


NHAN_val = [
    (
        'tìm hiểu cho anh Minh cơ ford plat form của clap Play',
        'tìm hiểu cho anh Workers for Platforms của Cloudflare',
    ),
    ('giải thích cho anh về cave của clap Play', 'giải thích cho anh về KV của Cloudflare'),
    ('cave là gì', 'KV là gì'),
    ('vẫn không nhận ra huyết áp Action luôn', 'vẫn không nhận ra GitHub Actions luôn'),
    ('anh hỏi về khít half action', 'anh hỏi về GitHub Actions'),
    ('xin chào Naôta', 'xin chào Naota'),
    ('xem đơn trên pan cake', 'xem đơn trên Pancake'),
]
for cu_val, moi_val in NHAN_val:
    verify(
        f'nhận: {cu_val!r} -> {moi_val!r}', vb.safe_transcript_rewrite(cu_val, moi_val) == moi_val
    )

CHAN_val = [
    ('mở trang việc', 'mở trang Webhook'),  # từng LỌT: so mặt chữ được 0,67
    ('mở trang kênh', 'mở trang Canva'),
    ('mở lịch', 'mở Slack'),
    ('trả lời khách đi', 'trở thành khách đi'),
    ('Em phải trả lời vâng', 'Em phải trở thành Vân'),
    ('không gửi nữa', 'có gửi nữa'),
    ('xoá hết đơn hôm nay', 'delete hết đơn hôm nay'),
    ('tắt quảng cáo đi', 'bật quảng cáo đi'),
    ('chuyển năm triệu', 'chuyển nam triệu'),
    ('gửi email cho sếp', 'gửi Zalo cho sếp'),
    ('nhắn cho Lan', 'nhắn cho Lane'),
    ('đừng gửi', 'don send'),
]
for cu_val, moi_val in CHAN_val:
    verify(
        f'chặn: {cu_val!r} -> {moi_val!r}', vb.safe_transcript_rewrite(cu_val, moi_val) == cu_val
    )

verify(
    'chặn: viết lại gần hết câu',
    vb.safe_transcript_rewrite(
        'anh đi chợ mua rau về nấu cơm', 'and she chose more roll voter comb'
    )
    == 'anh đi chợ mua rau về nấu cơm',
)

# == Đường lùi: bộ não chính nhận câu gốc KÈM lời dặn, không kèm câu bị chặn ==
gen_item = vb.GHI_CHU_CAU_NGHE
verify(
    'lời dặn: không giải thích chuyện nghe nhầm',
    'KHÔNG giải thích' in gen_item and 'em hiểu X là Y' in gen_item,
)
verify('lời dặn: việc ra ngoài vẫn hỏi xác nhận', 'xác nhận' in gen_item)
verify('lời dặn: không có dấu gạch dài', chr(0x2014) not in gen_item)
code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
khoi = code_text[
    code_text.index('async def _giu_cau_goc():') : code_text.index('async def _ap_dien_giai(')
]
verify(
    'main: _giu_cau_goc gửi câu GỐC kèm GHI_CHU_CAU_NGHE cho bộ não chính',
    'original_message + "\\n\\n" + voice_brain.GHI_CHU_CAU_NGHE' in khoi,
)
verify(
    'main: _giu_cau_goc KHÔNG đưa câu bộ não giọng hiểu (có thể đổi nghĩa) cho bộ não chính',
    'nghe'
    not in khoi.replace('câu vừa nghe', '')
    .replace('nghe nhầm', '')
    .replace('GHI_CHU_CAU_NGHE', ''),
)

if _breaks:
    print('\nFAIL:', len(_breaks), _breaks)
    raise SystemExit(1)
print('\nOK - dien_giai_thuat_ngu')
