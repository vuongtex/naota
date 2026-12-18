"""Hồi quy: phiên Codex (hoặc bất kỳ client MCP nào) gọi tool Naota mà KHÔNG tự
chèn header.

Bối cảnh (sự cố): hub chỉ biết brain qua header `X-Naota-Vault`, và chỗ DUY
NHẤT ghi header đó là khi CHÍNH Naota khởi động tiến trình engine
(`mcp_hub.codex_vault_override` nhét vào argv `-c`, các engine khác ghi file
cấu hình riêng từng lượt). Profile dùng chung
`~/.codex/<tên>.config.toml` thì cố ý không mang header - nên MỌI phiên Codex do người dùng tự
mở đều tới hub với `vault_root = None`, và `naota_task` fail-closed với câu
"chưa biết đang làm việc trên brain nào". Người dùng không có cách nào biết
thiếu cái gì.

Luật sau khi sửa:
  1. Có header hợp lệ  -> dùng header, KHÔNG thêm dòng ghi chú nào (đường
     cũ, không đổi).
  2. Không header      -> lấy brain của cuộc trò chuyện được cập nhật GẦN
     NHẤT ("brain đang mở"), và MỌI kết quả tool của lượt đó kèm một dòng
     nói rõ đang chạy brain nào.
  3. Chưa có phiên nào -> nếu BRAINS_DIR chỉ có đúng MỘT brain thì dùng nó
     (không thể nhầm).
  4. Không suy ra được -> vẫn lỗi, nhưng lỗi phải NÊU ĐÍCH DANH việc thiếu
     header và cách chữa.

Chạy:
    python tests/run.py hub_brain_mac_dinh
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

_SCRATCH = Path(tempfile.mkdtemp(prefix='naota-hub-brain-'))
_BRAINS = _SCRATCH / 'brains'
(_BRAINS / 'Brain Default' / 'Naota').mkdir(parents=True, exist_ok=True)
(_BRAINS / 'Brain Phu' / 'Naota').mkdir(parents=True, exist_ok=True)

os.environ['NAOTA_STATE_DIR'] = str(_SCRATCH / 'state')
os.environ['NAOTA_SESSIONS_DB'] = str(_SCRATCH / 'conversations.db')
os.environ['BRAINS_DIR'] = str(_BRAINS)
(_SCRATCH / 'state').mkdir(parents=True, exist_ok=True)

import mcp_hub  # noqa: E402
import sessions  # noqa: E402
import tasks  # noqa: E402

failures = []

MAC_DINH = str((_BRAINS / 'Brain Default').resolve())
PHU = str((_BRAINS / 'Brain Phu').resolve())


def expect(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        failures.append(name)


# ── hàng đợi Kanban thật, nhưng nằm trong thư mục tạm
# ────────────────────────
tasks._FEATURE = tasks.TasksFeature(
    tasks.TasksDeps(
        brain_root=lambda b: b or MAC_DINH,
        atomic_write_text=lambda p, s: Path(p).write_text(s, encoding='utf-8'),
        execute_workflow=lambda *a, **k: None,
        workflows_dir=lambda b: Path(b) / 'workflows',
        build_system_prompt=lambda b: '',
        aux_model=lambda: None,
        safe_tools=[],
        state_dir=_SCRATCH / 'state',
    )
)


class Req:
    """Đủ giống Request của starlette cho `mcp_hub.handle_http`."""

    def __init__(self, vault, body):
        self.headers = {'authorization': f'Bearer {mcp_hub.hub_token()}', 'x-naota-mode': 'full'}
        if vault is not None:
            self.headers['x-naota-vault'] = vault
        self._body = body

    async def json(self):
        return self._body


def _goi_body(name, args):
    # Lazy đang bật (nhiều connector) thì tool plugin nấp sau
    # `naota_run_tool`; gọi thẳng qua meta-tool cho cả hai chế độ đều chạy
    # một đường.
    return {
        'jsonrpc': '2.0',
        'id': 1,
        'method': 'tools/call',
        'params': {'name': 'naota_run_tool', 'arguments': {'name': name, 'args': args}},
    }


async def goi(vault, name, args):
    mcp_hub.invalidate_cache()
    mcp_hub.quen_brain_dang_mo()
    reply = await mcp_hub.handle_http(Req(vault, _goi_body(name, args)))
    data = json.loads(reply.body.decode('utf-8'))
    con = (data.get('result') or {}).get('content') or []
    return con[0]['text'] if con else json.dumps(data, ensure_ascii=False)


async def chay():
    # ── 1. Chưa có phiên chat nào, BRAINS_DIR có 2 brain -> không đoán bừa
    # ──
    ra = await goi(None, 'naota_task', {'op': 'list'})
    expect(
        'nhiều brain + chưa có phiên nào -> vẫn từ chối, không chạy nhầm brain',
        ra.startswith('ERROR:'),
    )
    expect('lỗi nêu đích danh header còn thiếu', 'X-Naota-Vault' in ra)
    expect('lỗi chỉ ra nguồn gây thiếu (cấu hình MCP phía client)', 'cấu hình MCP' in ra)

    # ── 2. Có header -> chạy, và KHÔNG kèm dòng ghi chú brain ──
    ra = await goi(MAC_DINH, 'naota_task', {'op': 'list'})
    expect('có header -> qua được cổng brain', not ra.startswith('ERROR: chưa biết'))
    expect('có header -> không thêm dòng ghi chú thừa', 'brain đang mở' not in ra)

    # ── 3. Không header, đã có phiên chat -> lấy brain của phiên gần nhất
    # ──
    store = sessions.get_store()
    session_id_old = store.create_session(brain=PHU)
    store.append_message(session_id_old, 'user', 'cuộc cũ')
    await asyncio.sleep(0.02)
    session_id_fresh = store.create_session(brain=MAC_DINH)
    store.append_message(session_id_fresh, 'user', 'cuộc đang nói')
    # Ghim cuộc CŨ: `list_sessions` xếp mục ghim lên đầu, nên đây là bẫy mà
    # một cách làm "lấy phiên đầu danh sách" sẽ rơi vào - nó trả Brain Phu
    # thay vì brain đang nói.
    store.set_pinned(session_id_old, True)

    ra = await goi(None, 'naota_task', {'op': 'list'})
    expect('không header -> chạy được bằng brain đang mở', not ra.startswith('ERROR:'))
    expect('nói rõ đang chạy trên brain nào', 'Brain Default' in ra)
    expect('mục ghim không cướp mất brain đang mở', 'Brain Phu' not in ra)

    # ── 4. op=add cũng phải chạy (tiêu chí nghiệm thu của sự cố) ──
    ra = await goi(None, 'naota_task', {'op': 'add', 'title': 'việc thử từ phiên Codex'})
    expect(
        'op=add chạy được mà không cần người dùng tự chèn header',
        'Mã việc:' in ra or 'Đã giao việc' in ra,
    )
    expect('op=add cũng nói rõ brain', 'Brain Default' in ra)

    # ── 5. Header trỏ vào thư mục không tồn tại -> vẫn rơi về, và nói rõ
    # header hỏng ──
    ra = await goi(str(_SCRATCH / 'khong-co-that'), 'naota_task', {'op': 'list'})
    expect(
        'header trỏ đường dẫn không có thật -> không chết câm',
        not ra.startswith('ERROR: chưa biết'),
    )
    expect(
        'báo rõ header có gửi nhưng không dùng được',
        'không có thật' in ra or 'không dùng được' in ra,
    )


asyncio.run(chay())


# ── 5b. Cột sessions.brain giữ BÍ DANH chứ không phải đường dẫn ────────
# Dashboard gửi "brain" cho brain mặc định; phiên tạo từ trước hay tạo sớm
# qua /sessions/{id}/model|project giữ nguyên chữ đó. Hub phải hiểu nó như
# phần còn lại của Naota, và một giá trị TƯƠNG ĐỐI như "." tuyệt đối không
# được resolve theo cwd thành một "brain".
def _phien_moi_nhat(brain):
    import time

    time.sleep(0.02)
    st = sessions.get_store()
    session_id = st.create_session(brain=brain)
    st.append_message(session_id, 'user', 'lượt mới nhất')
    mcp_hub.quen_brain_dang_mo()


_phien_moi_nhat('brain')
root, origin, _ = mcp_hub.resolve_vault('')
expect(
    "phiên mới nhất ghi 'brain' -> hiểu là Brain Default", root == MAC_DINH and origin == 'phien'
)
root, origin, _ = mcp_hub.resolve_vault(PHU)
expect('header hợp lệ vẫn thắng brain suy ra từ phiên', root == PHU and origin == 'header')

_phien_moi_nhat('.')
root, origin, _ = mcp_hub.resolve_vault('')
expect(
    "phiên mới nhất ghi '.' -> KHÔNG thành cwd của tiến trình", root != str(Path.cwd().resolve())
)
expect("'.' + nhiều brain -> fail-closed, không đoán", root is None and origin == '')

_phien_moi_nhat('Brain Phu')
root, origin, _ = mcp_hub.resolve_vault('')
expect('đường dẫn tương đối lạ + nhiều brain -> fail-closed', root is None)

_phien_moi_nhat(PHU)
root, origin, _ = mcp_hub.resolve_vault('')
expect('đường dẫn tuyệt đối chuẩn -> đúng brain đó', root == PHU and origin == 'phien')


# ── 6. BRAINS_DIR chỉ có MỘT brain -> rơi về chính nó, không cần phiên nào
# ──
async def chay_mot_brain():
    mot = _SCRATCH / 'brains-don'
    (mot / 'Brain Default').mkdir(parents=True, exist_ok=True)
    os.environ['BRAINS_DIR'] = str(mot)
    # Kho phiên RỖNG: `SessionStore.__init__` chốt db_path mặc định từ lúc
    # import nên đổi
    # `sessions.DB_PATH` không có tác dụng, phải dựng store trỏ thẳng vào DB trống.
    old = sessions._store
    sessions._store = sessions.SessionStore(_SCRATCH / 'trong.db')
    try:
        mcp_hub.quen_brain_dang_mo()
        root, origin, _ = mcp_hub.resolve_vault('')
        expect(
            'đúng một brain -> rơi về chính nó',
            root and Path(root).resolve() == (mot / 'Brain Default').resolve(),
        )
        expect("ghi nhận nguồn là 'duy-nhat'", origin == 'duy-nhat')
    finally:
        sessions._store = old
        os.environ['BRAINS_DIR'] = str(_BRAINS)
        mcp_hub.quen_brain_dang_mo()


asyncio.run(chay_mot_brain())

print(('ĐỎ: ' + str(len(failures))) if failures else 'XANH: tất cả đều qua')
sys.exit(1 if failures else 0)
