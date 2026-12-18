"""Codex app-server sống lâu cho ChatGPT Live (server/codex_realtime.py).

    python tests/run.py codex_realtime

Không chạy Codex thật: `popen_factory` dựng một tiến trình giả nói JSON-RPC qua
stdin/stdout. Khoá:
  - khởi động gửi `initialize` có capabilities.experimentalApi, rồi `initialized`, kèm cờ
    features.realtime_conversation trên dòng lệnh (Codex trước 0.159 tắt sẵn realtime);
  - request khớp đúng id, lỗi JSON-RPC thành AppServerError mang câu lỗi;
  - yêu cầu từ server (duyệt quyền...) bị từ chối ngay, không treo tiến trình;
  - thông báo đi đúng hàng đợi theo threadId; thread chưa đăng ký thì bỏ;
  - tiến trình chết: request đang chờ ném lỗi, hàng đợi nhận dấu `_exit`, get_app_server dựng lại.
"""

import _paths  # noqa: F401
import asyncio, json, os, queue, tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codexrt-'))

import codex_realtime  # noqa: E402

_breaks = []


def verify(label, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label)
    if not predicate:
        _breaks.append(label)


class _StdinPipe:
    """Parses every JSON line written by the client and hands it to the fake process."""

    def __init__(self, owner) -> None:
        self._owner = owner

    def write(self, chunk) -> None:
        for raw_line in chunk.splitlines():
            if not raw_line.strip():
                continue
            request = json.loads(raw_line)
            self._owner.sent.append(request)
            for answer in self._owner._handler(request) or ():
                self._owner.emit(answer)

    def flush(self) -> None:
        return None


class _StdoutPipe:
    def __init__(self, owner) -> None:
        self._owner = owner

    def readline(self):
        item = self._owner._out.get()
        if item is None:
            return ''
        return json.dumps(item) + '\n'


class FakeProc:
    """A fake Codex process: whatever is written to stdin, `handler` decides what comes back."""

    def __init__(self, argv, handler) -> None:
        self.argv, self._handler = argv, handler
        self.sent, self.returncode = [], None
        self._out = queue.Queue()
        self.stdin, self.stdout = _StdinPipe(self), _StdoutPipe(self)

    def emit(self, msg) -> None:
        self._out.put(msg)

    def die(self) -> None:
        self.returncode = 1
        self._out.put(None)

    def poll(self):
        return self.returncode

    def kill(self) -> None:
        self.die()

    def wait(self, timeout=None):
        return self.returncode


def fallback_handler(msg):
    if msg.get('method') == 'initialize':
        return [{'id': msg['id'], 'result': {'userAgent': 'fake'}}]
    if msg.get('method') == 'thread/start':
        return [{'id': msg['id'], 'result': {'thread': {'id': 'th-1'}}}]
    if msg.get('method') == 'boom':
        return [
            {'id': msg['id'], 'error': {'code': -32600, 'message': 'thread không hỗ trợ realtime'}}
        ]
    return list()


spawned = []


def spawn_fake(argv, **kw):
    fake = FakeProc(argv, fallback_handler)
    spawned.append(fake)
    return fake


async def main() -> None:
    backend = codex_realtime.AppServer('codex-fake', popen_factory=spawn_fake)
    await backend.ensure_started()
    p = spawned[-1]
    verify(
        'dòng lệnh bật cờ realtime và chạy app-server',
        p.argv[1:] == ['-c', 'features.realtime_conversation=true', 'app-server'],
    )
    bootstrap = p.sent[0]
    verify(
        'initialize có capabilities.experimentalApi',
        bootstrap.get('method') == 'initialize'
        and bootstrap['params'].get('capabilities', {}).get('experimentalApi') is True,
    )
    verify(
        'gửi thông báo initialized sau initialize',
        any(mat.get('method') == 'initialized' and 'id' not in mat for mat in p.sent),
    )

    resp = await backend.request('thread/start', {'ephemeral': True})
    verify('request trả result khớp id', resp.get('thread', {}).get('id') == 'th-1')

    try:
        await backend.request('boom', {})
        verify('lỗi JSON-RPC thành AppServerError', False)
    except codex_realtime.AppServerError as exc:
        verify('lỗi JSON-RPC thành AppServerError mang câu lỗi', 'realtime' in str(exc))

    que = backend.subscribe('th-1')
    p.emit(
        {
            'method': 'thread/realtime/transcript/delta',
            'params': {'threadId': 'th-1', 'role': 'user', 'delta': 'chào'},
        }
    )
    p.emit(
        {
            'method': 'thread/realtime/transcript/delta',
            'params': {'threadId': 'khac', 'role': 'user', 'delta': 'x'},
        }
    )
    received = await asyncio.wait_for(que.get(), 2)
    verify('thông báo đúng thread vào đúng hàng đợi', received['params']['delta'] == 'chào')
    await asyncio.sleep(0.06)
    verify('thông báo thread khác không lọt vào', que.empty())

    p.emit(
        {
            'id': 99,
            'method': 'item/commandExecution/requestApproval',
            'params': {'threadId': 'th-1'},
        }
    )
    await asyncio.sleep(0.12)
    blocked = [mat for mat in p.sent if mat.get('id') == 99]
    verify('yêu cầu duyệt quyền từ server bị từ chối', bool(blocked) and 'error' in blocked[0])

    backend.unsubscribe('th-1')
    p.emit(
        {'method': 'thread/realtime/transcript/delta', 'params': {'threadId': 'th-1', 'delta': 'y'}}
    )
    await asyncio.sleep(0.06)
    verify('huỷ đăng ký thì không nhận nữa', que.empty())

    q2_val = backend.subscribe('th-2')
    queued = asyncio.ensure_future(backend.request('im/lang', {}, timeout=5))
    await asyncio.sleep(0.06)
    p.die()
    try:
        await asyncio.wait_for(queued, 2)
        verify('tiến trình chết thì request đang chờ ném lỗi', False)
    except codex_realtime.AppServerError:
        verify('tiến trình chết thì request đang chờ ném lỗi', True)
    ev_val = await asyncio.wait_for(q2_val.get(), 2)
    verify('hàng đợi nhận dấu _exit khi tiến trình chết', ev_val.get('method') == '_exit')
    verify('alive = False sau khi chết', backend.alive is False)

    codex_realtime._SERVER = backend
    codex_realtime._popen_factory = spawn_fake
    codex_realtime._find_cli = lambda: 'codex-fake'
    brand_new = await codex_realtime.get_app_server()
    verify(
        'get_app_server dựng lại tiến trình mới khi bản cũ chết',
        brand_new is not backend and brand_new.alive,
    )
    again_val = await codex_realtime.get_app_server()
    verify('get_app_server dùng lại bản đang sống', again_val is brand_new)
    codex_realtime._SERVER = None
    codex_realtime._find_cli = lambda: None
    try:
        await codex_realtime.get_app_server()
        verify('không có Codex CLI thì báo lỗi dễ hiểu', False)
    except codex_realtime.AppServerError as exc:
        verify('không có Codex CLI thì báo lỗi dễ hiểu', 'Codex' in str(exc))


asyncio.run(main())

codex_realtime._find_cli = lambda: 'codex-fake'
good, why = codex_realtime.realtime_available({'model': {'openai_oauth': {'refresh_token': 'r'}}})
verify('có Codex và đã nối ChatGPT -> dùng được', good is True)
codex_realtime._codex_logged_in = lambda: False
good, why = codex_realtime.realtime_available({'model': {}})
verify('chưa nối ChatGPT -> không dùng được, lý do no_login', good is False and why == 'no_login')
codex_realtime._find_cli = lambda: None
good, why = codex_realtime.realtime_available({'model': {'openai_oauth': {'refresh_token': 'r'}}})
verify('không có Codex CLI -> lý do no_cli', good is False and why == 'no_cli')

# Chọn bản Codex: bản MỚI NHẤT đủ 0.153; chỉ có bản cũ thì lý do old_cli
# (0.147 bị OpenAI từ chối vì gửi thừa session.model, đo).
import importlib

cr_val = importlib.reload(codex_realtime)
cr_val._candidate_clis = lambda: ['old.exe', 'mid.exe', 'new.exe']
cr_val._version_of = lambda p: {
    'old.exe': (0, 147, 0),
    'mid.exe': (0, 153, 4),
    'new.exe': (0, 158, 0),
}[p]
verify('chọn bản Codex mới nhất đủ điều kiện', cr_val._find_cli() == 'new.exe')
cr_val._candidate_clis = lambda: ['old.exe']
verify(
    'chỉ có Codex cũ -> None, lý do old_cli',
    cr_val._find_cli() is None and cr_val._LAST_CLI_REASON == 'old_cli',
)
good, why = cr_val.realtime_available({'model': {'openai_oauth': {'refresh_token': 'r'}}})
verify('realtime_available báo old_cli', good is False and why == 'old_cli')
cr_val._candidate_clis = lambda: []
verify(
    'không có Codex nào -> lý do no_cli',
    cr_val._find_cli() is None and cr_val._LAST_CLI_REASON == 'no_cli',
)

if _breaks:
    print('\nFAIL:', len(_breaks), _breaks)
    raise SystemExit(1)
print('\nOK - codex realtime app-server')
