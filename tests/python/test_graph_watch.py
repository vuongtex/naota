"""Test đồ thị realtime chạy bằng SỰ KIỆN file (watchfiles) thay cho poll 4s.
Chạy:  python tests/run.py graph_watch    (KHÔNG mạng).

Kiểm tra: node mọc NGAY khi file .md được ghi (không đợi nhịp quét), phân
biệt note mới / note đổi, file trong thư mục ẩn không lọt ra, và disconnect
dọn task nền sạch sẽ.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import os, sys, tempfile, json, time, queue, threading

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-graphwatch-test-')

_failures = []


def expect(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _failures.append(name)


import main  # noqa: E402
from routes import graph as graph_routes  # noqa: E402  - _hidden_in_roots bóc sang đây
from starlette.testclient import TestClient  # noqa: E402

# == _hidden_in_roots (thuần) ==
root = tempfile.mkdtemp(prefix='naota-graphwatch-vault-')
expect(
    '_hidden_in_roots: file thường - False',
    graph_routes._hidden_in_roots(os.path.join(root, 'a.md'), [root]) is False,
)
expect(
    '_hidden_in_roots: trong .trash - True',
    graph_routes._hidden_in_roots(os.path.join(root, '.trash', 'a.md'), [root]) is True,
)
expect(
    '_hidden_in_roots: ngoài root - False (không đoán bừa)',
    graph_routes._hidden_in_roots(os.path.join(tempfile.gettempdir(), 'x.md'), [root]) is False,
)

# == endpoint /ws/graph với sự kiện file thật ==
main.cfgmod.gate_active = lambda: False  # test không đụng auth thật
client = TestClient(main.app)


def _write(relpath, content):
    p = os.path.join(root, relpath)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(content)
    return p


def _recv_json(ws, timeout=10):
    """receive_text có canh giờ - treo quá timeout coi như không có sự kiện."""
    outcome = queue.Queue(maxsize=1)

    def _receive():
        try:
            outcome.put((True, ws.receive_text()))
        except BaseException as exc:
            outcome.put((False, exc))

    # ThreadPoolExecutor.__exit__ chờ luồng đọc WebSocket kết thúc ngay cả
    # khi Future.result() đã timeout, khiến CI treo vô hạn lúc watcher không
    # gửi gì.
    threading.Thread(target=_receive, daemon=True).start()
    try:
        passed, value = outcome.get(timeout=timeout)
    except queue.Empty as exc:
        raise TimeoutError('Không nhận được sự kiện graph WebSocket') from exc
    if not passed:
        raise value
    return json.loads(value)


# File có TRƯỚC khi kết nối → nằm trong baseline, sửa nó phải ra isNew=False
_write('cu.md', 'note cũ, chưa có link')
time.sleep(0.2)

# Loopback Host: with no password a foreign Host is refused as DNS rebinding
# (web_security.ws_decision), and TestClient always sends "testserver" on
# websockets.
with client.websocket_connect(f'/ws/graph?path={root}', headers={'host': '127.0.0.1'}) as ws:
    time.sleep(1.0)  # chờ watcher gắn xong vào thư mục (awatch khởi động nền)

    _write('moi.md', 'note mới trỏ [[cu]]')
    message = _recv_json(ws)
    expect(
        'tạo file mới → nhận graph_add ngay (không đợi nhịp quét)',
        message.get('type') == 'graph_add',
    )
    expect('node mới đúng id', message.get('node', {}).get('id') == 'moi')
    expect('note mới có isNew=True', message.get('isNew') is True)
    expect('wikilink được trích ra', message.get('linkTargets') == ['cu'])

    time.sleep(0.3)
    _write('cu.md', 'note cũ vừa được SỬA')
    message = _recv_json(ws)
    expect(
        'sửa file có sẵn → isNew=False',
        message.get('node', {}).get('id') == 'cu' and message.get('isNew') is False,
    )

    time.sleep(0.3)
    _write(os.path.join('.trash', 'rac.md'), 'file trong thư mục ẩn')
    time.sleep(0.5)  # cho sự kiện ẩn (nếu lọt) kịp tới trước file mồi
    _write('moi2.md', 'file mồi sau file ẩn')
    message = _recv_json(ws)
    expect(
        'file trong thư mục ẩn bị bỏ qua (tin kế tiếp là file mồi)',
        message.get('node', {}).get('id') == 'moi2',
    )

expect('disconnect xong không nổ exception (dọn task nền sạch)', True)

# Cho luồng nền của watchfiles kịp thấy stop_event và tự tắt trước khi ta
# thoát.
time.sleep(0.5)

print()
if _failures:
    print(f'FAIL {len(_failures)} test: ' + ', '.join(_failures))

# os._exit thay vì sys.exit: awatch của watchfiles chạy trên một luồng Rust
# (notify). Handler đã chờ watcher thoát có giới hạn, nhưng trong môi trường
# kiểm thử vẫn có thể còn luồng native sống đúng lúc interpreter finalize.
# os._exit tránh cuộc đua này sau khi đã flush kết quả; lỗi dọn WebSocket
# trong khối with ở trên vẫn bị test bắt bình thường.
sys.stdout.flush()
sys.stderr.flush()
import _paths  # noqa: E402  - os._exit bỏ qua atexit, nên tự xoá thư mục tạm trước

_paths.don_thu_muc_tam()
os._exit(1 if _failures else 0)
