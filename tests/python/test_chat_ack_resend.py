"""Each typed chat message gets an acknowledgement, and resending it on a new socket is harmless.

    python tests/run.py chat_ack_resend      (works offline)

Background: on phones a message would sometimes vanish without a trace, not even in History. The
user pressed Enter, saw the spinner, switched to another app, came back, and the whole exchange
was gone. The OS had killed the socket while the page still believed it was OPEN, so the message
never arrived and the next resync rendered the chat without it.

What this file holds in place (the page's half, holding a message until it is acked and resending
it, is in tests/js/test_chat_races.js):
  1. Once the server has stored a message that carries a `client_msg_id`, it sends a `chat_ack`.
  2. If the same `client_msg_id` arrives a second time (the page resends it on its next socket),
     the ack is marked `dup` and no second turn is started.
"""

import _paths  # noqa: F401 - puts server/ on sys.path
import asyncio, collections, functools, importlib.util, json, sys, time  # noqa: E401
from types import SimpleNamespace

from starlette.websockets import WebSocketDisconnect

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore

FAKE_PROVIDER = ('openrouter', 'api', 'test-key', 'test-model')


class _ScriptedWebSocket:
    """Hands the endpoint a fixed list of client frames, records everything sent back, and
    signals a disconnect when the list runs out."""

    cookies = {}

    def __init__(self, frames, pause=0.0) -> None:
        self._payloads = collections.deque(json.dumps(frame) for frame in frames)
        self.pause = pause
        self.sent = []
        self.accepted = False
        self.close_code = None

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code=None) -> None:
        self.close_code = code

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if not self._payloads:
            raise WebSocketDisconnect()
        if self.pause:
            await asyncio.sleep(self.pause)
        return self._payloads.popleft()

    def frames_of(self, kind):
        return [frame for frame in self.sent if frame.get('type') == kind]


def _acks(sock):
    """The chat_ack frames a socket was sent (test_chat_socket_message_error imports this)."""
    return sock.frames_of('chat_ack')


async def async_noop(*_args, **_kwargs) -> None:
    return


async def no_compaction(*_args, **_kwargs):
    return False


def _stub_turn(monkeypatch, runtime, store, turn_log) -> None:
    """Swap out everything a chat turn reaches, leaving only the ack bookkeeping real."""

    async def stream_one_answer(*_args, **_kwargs):
        turn_log.append(1)

        async def answer_chunks():
            await asyncio.sleep(0.02)
            yield {'type': 'text', 'content': 'answer'}

        return answer_chunks()

    def nothing(*_args, **_kwargs):
        return None

    patches = {
        main: {
            '_CHAT_RUNTIME': runtime,
            'get_store': lambda: store,
            '_chat_provider': lambda _cfg: FAKE_PROVIDER,
            '_reasoning_level': lambda _cfg: 'off',
            'build_system_prompt': lambda _brain, **_kw: 'system',
            'claude_engine': lambda **_kwargs: SimpleNamespace(session_id=None),
            'log_conversation': nothing,
            '_schedule_cancel_action': async_noop,
            '_api_stream_mcp': stream_one_answer,
        },
        main.cfgmod: {
            'gate_active': lambda: False,
            'read_settings': lambda: {'model': {}},
        },
        main.channel_context: {'build_channel_block': lambda *_a, **_k: ''},
        main.usage_store: {'record': nothing},
        main.compaction: {'maybe_compact': no_compaction},
        main.learn_feature: {'enqueue': async_noop},
    }
    for target, attributes in patches.items():
        for name, value in attributes.items():
            monkeypatch.setattr(target, name, value)


def fresh_chat(monkeypatch, tmp_path):
    runtime = ChatRuntime()
    store = SessionStore(tmp_path / 'conversations.db')
    turn_log = []
    _stub_turn(monkeypatch, runtime, store, turn_log)
    return runtime, store, turn_log


def typed(text, session_id, client_id=None):
    frame = {'message': text, 'brain': 'brain', 'session_id': session_id}
    if client_id is not None:
        frame['client_msg_id'] = client_id
    return frame


async def _wait(predicate, timeout=10.0):
    """Poll `predicate` until it holds (True) or `timeout` runs out (its last value)."""
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            return predicate()
        await asyncio.sleep(0.01)
    return True


def stored_roles(store, session_id):
    return [row['role'] for row in store.get_messages(session_id)]


def turn_finished(runtime, store, session_id):
    return runtime.get_job(session_id) is None and len(store.get_messages(session_id)) >= 2


async def _deliver(frames):
    """Run the chat endpoint on a scripted socket carrying `frames`; returns that socket."""
    sock = _ScriptedWebSocket(frames)
    await main.websocket_endpoint(sock)
    return sock


def runs_async(scenario):
    """Let pytest call an async test (with its fixtures) as a plain function."""

    @functools.wraps(scenario)
    def runner(*args, **kwargs):
        asyncio.run(scenario(*args, **kwargs))

    return runner


@runs_async
async def test_resend_is_acked_once_and_runs_once(monkeypatch, tmp_path) -> None:
    runtime, store, turn_log = fresh_chat(monkeypatch, tmp_path)
    frame = typed('hello there', 's-ack', 'c1')

    first = await _deliver([frame])
    first_acks = _acks(first)
    assert (
        first_acks and first_acks[0]['client_msg_id'] == 'c1' and first_acks[0]['dup'] is False
    ), first.sent
    assert await _wait(lambda: turn_finished(runtime, store, 's-ack')), 'turn did not finish'

    # The page sends the very same frame again once it has reconnected.
    again = await _deliver([frame])
    again_acks = _acks(again)
    assert (
        again_acks and again_acks[0]['dup'] is True and again_acks[0]['running'] is False
    ), again.sent
    await asyncio.sleep(0.05)
    roles = stored_roles(store, 's-ack')
    assert roles == ['user', 'assistant'], roles
    assert len(turn_log) == 1, 'the resend ran the turn a second time'


@runs_async
async def test_resend_while_running_is_dup_and_running(monkeypatch, tmp_path) -> None:
    runtime, store, turn_log = fresh_chat(monkeypatch, tmp_path)
    frame = typed('long job', 's-run', 'c2')
    sock = await _deliver([frame, frame])
    acks = _acks(sock)
    assert [ack['dup'] for ack in acks] == [False, True], sock.sent
    assert acks[1]['running'] is True
    assert not sock.frames_of('error'), 'a resend must not get the busy error'
    assert await _wait(lambda: runtime.get_job('s-run') is None)
    assert stored_roles(store, 's-run') == ['user', 'assistant']
    assert len(turn_log) == 1


@runs_async
async def test_message_without_id_is_unchanged(monkeypatch, tmp_path) -> None:
    runtime, store, _ = fresh_chat(monkeypatch, tmp_path)
    sock = await _deliver([typed('no id', 's-old')])
    # A page older than acks sends no id: it gets no ack back, yet the turn runs as before.
    assert not _acks(sock)
    assert await _wait(lambda: turn_finished(runtime, store, 's-old'))


if __name__ == '__main__':
    if importlib.util.find_spec('pytest') is None:
        print('skipped: pytest is not installed')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
