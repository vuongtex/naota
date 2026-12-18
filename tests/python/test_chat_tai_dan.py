"""Khung chat tải dần: mở hội thoại chỉ kéo phần đuôi, cuộn lên mới lấy khúc cũ
hơn.

    python tests/run.py chat_tai_dan

Lỗi đã gặp: vào một cuộc chat siêu dài thì màn dựng cả nghìn bong bóng một lượt,
khựng vài giây rồi hay đứng lưng chừng thay vì rơi xuống câu trả lời gần nhất.

Hai chỗ dễ làm sai, và test này canh đúng hai chỗ đó:

1. `limit` PHẢI không bắt buộc. Rất nhiều đường khác trong server vẫn gọi get_messages để
   dựng ngữ cảnh cho engine; đổi mặc định thành "chỉ 30 tin cuối" là im lặng cắt trí nhớ
   của Naota giữa cuộc mà không ai thấy lỗi nào.

2. Con trỏ phải là CẶP (ts, id) chứ không chỉ mỗi id. Thứ tự hiển thị là `ORDER BY ts, id`,
   mà tin ghi bù (bot, việc nền) có id lớn trong khi mốc giờ nhỏ. Con trỏ chỉ có id sẽ nhảy
   cóc qua vài tin hoặc trả lại tin đã hiện - cả hai đều lặng thinh."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-taidan-'))

from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
from sessions import get_store  # noqa: E402

breaks = []


def verify(label, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(add) + ']') if not predicate and add else '')
    )
    if not predicate:
        breaks.append(label)


knowledge = tempfile.mkdtemp(prefix='naota-brain-taidan-')
st_val = get_store()
sess_id = 'cuoc-sieu-dai'
st_val.get_or_create(sess_id, brain=knowledge, engine='cli', model='x')
for idx in range(100):
    st_val.append_message(sess_id, 'user' if idx % 2 == 0 else 'assistant', f'tin so {idx}')

ch2 = TestClient(main.app, base_url='http://127.0.0.1')


def chu_fn(ds_val):
    return [mat['content'] for mat in ds_val]


# == 1. Khuôn cũ không đổi ==
entry = ch2.get(f'/sessions/{sess_id}').json()
verify('không truyền limit thì vẫn trả CẢ hội thoại', len(entry.get('messages', [])) == 100)
verify('thiếu limit thì không kèm has_more (giữ nguyên khuôn cũ)', 'has_more' not in entry)
verify('get_messages của kho phiên vẫn trả đủ', len(st_val.get_messages(sess_id)) == 100)

# == 2. Mở hội thoại: chỉ phần ĐUÔI ==
entry = ch2.get(f'/sessions/{sess_id}?limit=30').json()
ds_val = entry.get('messages', [])
verify('limit=30 trả đúng 30 tin', len(ds_val) == 30)
verify(
    'và đó là 30 tin CUỐI', chu_fn(ds_val)[0] == 'tin so 70' and chu_fn(ds_val)[-1] == 'tin so 99'
)
verify(
    'xếp xuôi (cũ trước) để dựng bong bóng đúng thứ tự',
    [mat['ts'] for mat in ds_val] == sorted(mat['ts'] for mat in ds_val),
)
verify('báo còn tin phía trên', entry.get('has_more') is True)
verify('kèm tổng số tin của cả cuộc', entry.get('total') == 100)

# == 3. Cuộn lên: khúc cũ hơn ==
dau_val = ds_val[0]
d2 = ch2.get(
    f'/sessions/{sess_id}/messages',
    params={'limit': 30, 'before_ts': dau_val['ts'], 'before_id': dau_val['id']},
).json()
ds2_val = d2.get('messages', [])
verify('khúc kế trả đúng 30 tin', len(ds2_val) == 30)
verify(
    'nối LIỀN ngay trước khúc trước, không sót không lặp',
    chu_fn(ds2_val)[0] == 'tin so 40' and chu_fn(ds2_val)[-1] == 'tin so 69',
)
verify('vẫn còn tin phía trên', d2.get('has_more') is True)

gom_val, truoc_val, vong_val = [], ds2_val[0], 0
while vong_val < 20:
    vong_val += 1
    ret = ch2.get(
        f'/sessions/{sess_id}/messages',
        params={'limit': 30, 'before_ts': truoc_val['ts'], 'before_id': truoc_val['id']},
    ).json()
    lo_val = ret.get('messages', [])
    if not lo_val:
        break
    gom_val = lo_val + gom_val
    truoc_val = lo_val[0]
    if not ret.get('has_more'):
        break
verify('kéo tiếp tới đầu cuộc thì gom đủ 40 tin còn lại', len(gom_val) == 40, len(gom_val))
verify('và đúng từ tin đầu tiên', chu_fn(gom_val)[0] == 'tin so 0' if gom_val else False)
verify('vòng kéo dừng lại chứ không quay mãi', vong_val < 20, vong_val)

# == 4. Mốc giờ KHÔNG tăng đều ==
SID2 = 'cuoc-lech-gio'
st_val.get_or_create(SID2, brain=knowledge, engine='cli', model='x')
st_val.append_message(SID2, 'user', 'A')
st_val.append_message(SID2, 'assistant', 'B')
with st_val._lock:  # ghi thẳng một tin có id LỚN NHẤT nhưng mốc giờ SỚM NHẤT
    st_val._conn.execute(
        'INSERT INTO messages (session_id, role, content, ts) VALUES (?,?,?,?)',
        (SID2, 'user', 'Z-som-nhat', 1.0),
    )
    st_val._conn.commit()
d3 = ch2.get(f'/sessions/{SID2}?limit=2').json()
ds3 = d3.get('messages', [])
verify(
    'tin mốc giờ sớm nhất không lọt vào khúc cuối dù id lớn nhất',
    chu_fn(ds3) == ['A', 'B'],
    chu_fn(ds3),
)
d4 = ch2.get(
    f'/sessions/{SID2}/messages',
    params={'limit': 5, 'before_ts': ds3[0]['ts'], 'before_id': ds3[0]['id']},
).json()
verify(
    'cuộn lên lấy đúng tin ghi bù, không trả lại tin đang hiện',
    chu_fn(d4.get('messages', [])) == ['Z-som-nhat'],
    chu_fn(d4.get('messages', [])),
)
verify('tới đầu cuộc thì has_more tắt', d4.get('has_more') is False)

# == 5. Ca biên ==
verify(
    'phiên không tồn tại trả 404', ch2.get('/sessions/khong-co-that/messages').status_code == 404
)
st_val.get_or_create('cuoc-rong', brain=knowledge, engine='cli', model='x')
d5 = ch2.get('/sessions/cuoc-rong?limit=30').json()
verify(
    'cuộc chưa có tin nào: rỗng và không còn gì phía trên',
    d5.get('messages') == [] and d5.get('has_more') is False and d5.get('total') == 0,
)
verify(
    'thiếu con trỏ thì rơi về khúc cuối, không nổ',
    chu_fn(ch2.get(f'/sessions/{sess_id}/messages', params={'limit': 3}).json()['messages'])
    == ['tin so 97', 'tin so 98', 'tin so 99'],
)

print('')
if breaks:
    print(f'ĐỎ {len(breaks)} mục')
    raise SystemExit(1)
print('Tất cả xanh.')
