"""Một tin bàn VỀ quy trình thì không được đem đi chạy quy trình. Chạy tay hoặc CI:

    python tests/run.py tin_ve_quy_trinh

Chuyện đã xảy ra: trong phiên workflow:<slug> ở trang Cộng sự, tin nào cũng bị lấy làm
`{{input}}` cho một lần chạy. Người dùng gõ hai câu hỏi về chính quy trình đó:

    "tôi muốn cập nhật lại workflow là có xuất bài viết ngay cả khi chưa đạt..."
    "Tự đánh giá lại quy trình với 7 bước hiện tại... Giảm số bước xuống..."

Thế là quy trình đem cả hai câu đi VIẾT BÀI: 7 bước, 640 giây, ăn vào hạn mức gói thuê bao, và
cuối cùng trả về bản kiểm duyệt article.md chẳng dính gì tới câu hỏi. Cũng lần chạy đó, câu báo
tiếng Anh của nhà cung cấp còn được in ra như KẾT QUẢ.

Test này kiểm đường graph Phase 10 (`_run_workflow_step`): câu báo hết lượt không được thành
kết quả của bước, và cũng KHÔNG được chuyển cho agent kiểm chứng (đốt thêm lượt của gói đã cạn).
Phép đoán "chạy hay trả lời" và chỗ nối của nó nằm ở test_workflow_chat.py và
test_workflow_chat_glue.py.

Không dùng mạng, không dùng engine thật: lớp 2 chạy bằng engine giả. Không có em dash.
"""

from _paths import ROOT  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
from types import SimpleNamespace

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-tinwf-'))

loi = []


def check(ten, dat):
    print(('ok   ' if dat else 'FAIL ') + ten)
    if not dat:
        loi.append(ten)


# --- 2. đường graph: câu báo hết lượt không được làm kết quả của bước
# Runner cũ đã chặn chuyện này (tests/python/test_workflow_turn_ws.py). Đường graph Phase 10
# dùng chung _run_workflow_step nhưng không soi câu trả về, nên cùng một câu tiếng Anh mà hai
# đường cho hai kết cục: đúng kiểu lỗi mà chú thích ở _workflow_agent_helpers dặn tránh bằng
# cách dùng chung code.
import main  # noqa: E402

HET_LUOT = "You've hit your session limit · resets 12pm (UTC)"
prompt_da_gui = []


class EngineGia:
    def __init__(self, su_kien):
        self.su_kien = su_kien

    async def query(self, prompt):
        prompt_da_gui.append(prompt)
        for ev in self.su_kien:
            yield ev


def xuong_engine(kich_ban):
    con_lai = list(kich_ban)
    prompt_da_gui.clear()

    def tao(sysprompt, model=None, provider='', extra_tools=()):
        if con_lai:
            return EngineGia(con_lai.pop(0))
        return EngineGia([{'type': 'final', 'content': ''}])

    return tao


def ho_so_agent(slug, surface=None):
    ten = {'nguoi-viet': 'Người viết'}.get(slug, slug)
    return ten, 'bạn là agent', 'claude-sonnet-4', 'anthropic-cli'


def chay_mot_buoc(noi_dung_tra_ve, verify=''):
    node = SimpleNamespace(id='n1', kind='model_step', agent='nguoi-viet')
    node.verify_agent, node.max_retries, node.metadata = verify, 1, {'legacy_index': 0}
    su_kien = []

    async def sink(ev):
        su_kien.append(ev)

    tao = xuong_engine([[{'type': 'final', 'content': noi_dung_tra_ve}]])
    buoc = main._run_workflow_step(node, 'viết bài', tao, ho_so_agent, sink, session_id='s1')
    return asyncio.run(buoc), su_kien


def loai(su_kien, kieu):
    return [ev for ev in su_kien if ev.get('type') == kieu]


ket_qua, su_kien = chay_mot_buoc(HET_LUOT, verify='nguoi-sua')
bao_loi = ket_qua.get('error', '')
check(
    'graph: hết lượt thì bước HỎNG và không có kết quả',
    ket_qua.get('error') and not ket_qua.get('output'),
)
check(
    'graph: thông báo lỗi bằng tiếng Việt, không chép nguyên câu tiếng Anh',
    'Hết lượt' in bao_loi and 'session limit' not in bao_loi,
)
check('graph: vẫn nhắc lại giờ reset mà nhà cung cấp báo', '12pm' in bao_loi)
check('graph: có phát step_error cho cột bên phải', loai(su_kien, 'step_error'))
check(
    'graph: KHÔNG gọi agent kiểm chứng, khỏi đốt thêm lượt của gói vừa cạn',
    len(prompt_da_gui) == 1 and not loai(su_kien, 'step_verify'),
)

# Ngược lại: bài viết có TRÍCH câu báo đó vẫn là bài viết thật.
BAI_CO_TRICH = (
    'Bài viết: khi gặp thông báo "You have reached your session limit" thì nên chờ '
    'tới giờ reset rồi làm tiếp.'
)
ket_qua, _ = chay_mot_buoc(BAI_CO_TRICH)
check(
    'graph: câu được TRÍCH trong bài không bị hiểu là hết lượt',
    not ket_qua.get('error') and ket_qua.get('output') == BAI_CO_TRICH,
)
ket_qua, _ = chay_mot_buoc('BẢN THẢO')
check(
    'graph: lần chạy bình thường giữ nguyên',
    not ket_qua.get('error') and ket_qua.get('output') == 'BẢN THẢO',
)

if loi:
    print(f'\nFAIL {len(loi)} muc: ' + ', '.join(loi))
    sys.exit(1)
print('\nOK - test_tin_ve_quy_trinh: tat ca pass')
