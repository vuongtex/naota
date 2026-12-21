"""Closing the browser tab halfway through a chat turn must not stop it: the turn finishes in
the background."""

import _paths  # noqa: F401
import asyncio
import importlib.util
import json
import sys
from types import SimpleNamespace

from fastapi import WebSocketDisconnect

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore

SESSION = 'session-background'
BACKGROUND_REPLY = 'ket qua nen'
FAKE_PROVIDER = ('openrouter', 'api', 'test-key', 'test-model')


class OneShotSocket:
    """A client that sends a single frame and disconnects right after."""

    cookies: dict = {}

    def __init__(self, frame) -> None:
        self.pending = [json.dumps(frame)]
        self.sent: list = []
        self.accepted = False
        self.close_code = None

    async def accept(self) -> None:
        self.accepted = True

    async def close(self, code=None) -> None:
        self.close_code = code

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self.pending:
            return self.pending.pop()
        raise WebSocketDisconnect()


async def ignore(*_args, **_kwargs) -> None:
    return


async def no_compaction(*_args, **_kwargs):
    return False


async def slow_answer(*_args, **_kwargs):
    async def chunks():
        await asyncio.sleep(0.030)
        yield {'type': 'text', 'content': BACKGROUND_REPLY}

    return chunks()


async def eventually(predicate, timeout=10.0):
    """Poll `predicate` until it is true or `timeout` seconds have passed.

    It once was a fixed 80 ms sleep, while the reply itself sleeps 30 ms and then writes to SQLite.
    On a loaded CI machine that was too short, so the test went red with no bug behind it; nobody
    noticed until CI started naming the failing test (test_ci_noi_ro_test_do.py). Polling returns
    as soon as the work is done, so the long limit costs nothing, and a turn that truly dies still
    fails after 10 seconds.
    """
    loop = asyncio.get_running_loop()
    stop_at = loop.time() + timeout
    while not predicate():
        if loop.time() >= stop_at:
            return predicate()
        await asyncio.sleep(0.010)
    return True


def install_fakes(monkeypatch, runtime, store) -> None:
    def nothing(*_args, **_kwargs):
        """Stand-in for the logging and usage writers, which this test does not care about."""

    # build_system_prompt also receives a `lang` keyword. A stub that took only the brain would
    # raise TypeError, the turn would die silently, and the test would end up covering the error
    # path instead of its own, hence the extra keywords.
    def system_prompt(_brain, **_kw):
        return 'system'

    for target, name, value in (
        (main, '_CHAT_RUNTIME', runtime),
        (main, 'get_store', lambda: store),
        (main, '_chat_provider', lambda _cfg: FAKE_PROVIDER),
        (main, '_reasoning_level', lambda _cfg: 'off'),
        (main, 'build_system_prompt', system_prompt),
        (main, 'claude_engine', lambda **_kwargs: SimpleNamespace(session_id=None)),
        (main, 'log_conversation', nothing),
        (main, '_schedule_cancel_action', ignore),
        (main, '_api_stream_mcp', slow_answer),
        (main.cfgmod, 'gate_active', lambda: False),
        (main.cfgmod, 'read_settings', lambda: {'model': {}}),
        (main.channel_context, 'build_channel_block', lambda *_a, **_k: ''),
        (main.usage_store, 'record', nothing),
        (main.compaction, 'maybe_compact', no_compaction),
        (main.learn_feature, 'enqueue', ignore),
    ):
        monkeypatch.setattr(target, name, value)


async def close_tab_mid_turn(monkeypatch, tmp_path) -> None:
    runtime = ChatRuntime()
    store = SessionStore(tmp_path / 'conversations.db')
    install_fakes(monkeypatch, runtime, store)
    frame = {'message': 'lam tiep khi dong tab', 'brain': 'brain', 'session_id': SESSION}

    await main.websocket_endpoint(OneShotSocket(frame))

    # The client is gone, yet the turn is still registered and running.
    assert runtime.get_job(SESSION) is not None

    def finished():
        return runtime.get_job(SESSION) is None and len(store.get_messages(SESSION)) >= 2

    assert await eventually(finished), 'việc nền không chạy xong trong 10 giây'

    rows = store.get_messages(SESSION)
    assert [row['role'] for row in rows] == ['user', 'assistant']
    assert rows[-1]['content'] == BACKGROUND_REPLY
    assert runtime.get_job(SESSION) is None


def test_websocket_disconnect_does_not_cancel_turn(monkeypatch, tmp_path) -> None:
    asyncio.run(close_tab_mid_turn(monkeypatch, tmp_path))


if __name__ == '__main__':
    # CI runs every file as a plain script, not under pytest. Without this block the file would
    # only define its test and exit 0, green without running a single assert. Seven files were
    # once in that state and hid four failing asserts (see CHANGELOG).
    if importlib.util.find_spec('pytest') is None:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
