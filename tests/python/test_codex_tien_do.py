"""Codex hiện bước đang chạy NGAY lúc bắt đầu, không im tới khi xong.

    python tests/run.py codex_tien_do      (KHÔNG mạng, Codex giả)

Khách báo: ra lệnh xong Naota "xử lý một lúc rồi đứng im". Một phần của chuyện
đó: nhánh Codex chỉ nghe `item.completed`, nên suốt lúc một lệnh dài chạy (cài
thư viện, quét file), khung chat không có gì mới, chỉ chữ "Naota đang suy
nghĩ..." đếm giờ, trông như treo. Đo trên Codex 0.160 thật: lệnh `ping` 5 giây
có `item.started` ở giây 8,8, `item.completed` ở giây 14.

Điều được ghim:
  1. CodexCLI phát `progress` ngay lúc `item.started`, TRƯỚC khi bước đó xong; `tool_call` lúc xong
     vẫn y như cũ (Telegram, việc nền, workflow đọc nó), kèm `id` để ghép cặp.
  2. Lượt chat web: bước bắt đầu thành khung `tool_call` (bước đang chạy + chip "Chạy lệnh: ..."),
     bước xong thành `tool_result` (đánh dấu xong), không thành bước đôi.
  3. Bước không có `item.started` (bản CLI cũ) vẫn hiện như trước, một `tool_call` lúc xong."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import sys
import tempfile
import time

import test_luot_chat_codex as harness  # dựng WebSocket giả + đẩy một lượt qua websocket_endpoint
from claude_cli import CodexCLI

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

_breaks = []


def verify(name, predicate, specifics='') -> None:
    print(('ok   ' if predicate else 'FAIL ') + name + ('' if predicate else f'  [{specifics!r}]'))
    if not predicate:
        _breaks.append(name)


# == 1. CodexCLI: progress tới trước khi bước xong ==
cmd_val = {
    'id': 'item_1',
    'type': 'command_execution',
    'command': 'npm install',
    'status': 'in_progress',
}
done_val = dict(cmd_val, status='completed', aggregated_output='added 312 packages')
program_text = '\n'.join(
    [
        'import json, time',
        f"print(json.dumps({json.dumps({'type': 'thread.started', 'thread_id': 't1'})}), flush=True)",
        f"print(json.dumps({json.dumps({'type': 'item.started', 'item': cmd_val})}), flush=True)",
        'time.sleep(1.2)',
        f"print(json.dumps({json.dumps({'type': 'item.completed', 'item': done_val})}), flush=True)",
        f"print(json.dumps({json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'xong'}})}), flush=True)",
        f"print(json.dumps({json.dumps({'type': 'turn.completed', 'usage': {}})}), flush=True)",
    ]
)
cli_val = CodexCLI(cwd=tempfile.gettempdir())
cli_val.cli_path = sys.executable
cli_val._build_args = lambda: [sys.executable, '-c', program_text]


async def _gom_fn():
    t0_val, output = time.monotonic(), []
    async for exc in cli_val.query('x'):
        output.append((round(time.monotonic() - t0_val, 2), exc))
    return output


evs_val = asyncio.run(_gom_fn())
loai = [exc['type'] for _, exc in evs_val]
prog = [(tmv, exc) for tmv, exc in evs_val if exc['type'] == 'progress']
tc = [(tmv, exc) for tmv, exc in evs_val if exc['type'] == 'tool_call']
verify(
    'Codex: item.started thành progress',
    len(prog) == 1 and prog[0][1]['name'] == 'command_execution',
    loai,
)
verify(
    'Codex: progress mang câu lệnh và id',
    bool(prog)
    and prog[0][1]['item'].get('command') == 'npm install'
    and prog[0][1]['id'] == 'item_1',
)
verify(
    'Codex: progress tới TRƯỚC lúc bước xong (không đợi lệnh chạy hết)',
    bool(prog) and bool(tc) and tc[0][0] - prog[0][0] >= 1.0,
    [(tmv, exc['type']) for tmv, exc in evs_val],
)
verify(
    'Codex: tool_call lúc xong vẫn như cũ, kèm cùng id',
    len(tc) == 1 and tc[0][1]['name'] == 'command_execution' and tc[0][1]['id'] == 'item_1',
)


# == 2. Lượt chat web: bắt đầu = bước đang chạy, xong = đánh dấu xong ==
class _CodexTienDo(harness._CodexGia):
    async def query(self, prompt):
        yield {
            'type': 'progress',
            'name': 'command_execution',
            'id': 'i1',
            'item': {'id': 'i1', 'type': 'command_execution', 'command': 'npm install'},
        }
        yield {
            'type': 'tool_call',
            'name': 'command_execution',
            'id': 'i1',
            'item': {
                'id': 'i1',
                'type': 'command_execution',
                'command': 'npm install',
                'aggregated_output': 'added 312 packages',
            },
        }
        yield {
            'type': 'tool_call',
            'name': 'pos_statistics',
            'id': 'i2',
            'item': {'id': 'i2', 'type': 'mcp_tool_call', 'tool': 'pos_statistics'},
        }
        yield {'type': 'text', 'content': 'Xong rồi anh.'}
        yield {
            'type': 'final',
            'content': 'Xong rồi anh.',
            'session_id': 'thread-codex-1',
            'tokens_in': 10,
            'tokens_out': 2,
        }


class _Patch:
    def __init__(self) -> None:
        self._undo = []

    def setattr(self, obj, name, value) -> None:
        self._undo.append((obj, name, getattr(obj, name)))
        setattr(obj, name, value)

    def undo(self) -> None:
        for obj, name, prior in reversed(self._undo):
            setattr(obj, name, prior)


harness._CodexGia = _CodexTienDo
mapping = _Patch()
try:
    import pathlib

    sock, _repo = harness._chay_mot_luot(
        mapping, pathlib.Path(tempfile.mkdtemp(prefix='naota-codex-td-'))
    )
finally:
    mapping.undo()
khung_val = [
    (gen_item.get('type'), gen_item.get('tool') or gen_item.get('content'))
    for gen_item in sock.sent
    if gen_item.get('type') in ('tool_call', 'tool_result')
]
verify(
    'web: bước bắt đầu thành tool_call, xong thành tool_result, không bước đôi',
    khung_val[:2] == [('tool_call', 'command_execution'), ('tool_result', 'added 312 packages')],
    khung_val,
)
verify(
    'web: bước không có item.started vẫn hiện một tool_call',
    khung_val[2:] == [('tool_call', 'pos_statistics')],
    khung_val,
)
initial = next((gen_item for gen_item in sock.sent if gen_item.get('type') == 'tool_call'), {})
verify(
    'web: bước đang chạy có chi tiết câu lệnh cho chip',
    'npm install' in str(initial.get('detail') or ''),
    initial,
)
verify(
    'web: lượt vẫn chạy trọn',
    any(
        gen_item.get('type') == 'response' and gen_item.get('content') == 'Xong rồi anh.'
        for gen_item in sock.sent
    )
    and not [gen_item for gen_item in sock.sent if gen_item.get('type') == 'error'],
)

print()
if _breaks:
    print(f'ĐỎ {len(_breaks)} mục: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('Tất cả xanh.')
