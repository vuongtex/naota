"""A typed message is confirmed by the server, and a resend after a dead socket
never runs twice.

    python tests/run.py chat_ack_resend      (no network)

on the phone, type, Enter, it spins, swipe to another app, and on return the
whole exchange is gone, not even in History; only sometimes. The phone had let
the socket die while the page still saw it OPEN, so the message went nowhere and
the resync redrew the chat without it.

Pinned here:
  1. The server answers `chat_ack` once it has stored a message that carries
     `client_msg_id`.
  2. The same `client_msg_id` again (the page resends on the next socket) is
     acked as `dup` and starts no second turn.
  3. The page holds each typed message until its ack, resends it from `hello`,
     drops a socket that gave no ack, and keeps showing a held message when the
     chat is redrawn from the server.
"""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import asyncio, json, time
from types import SimpleNamespace

from fastapi import WebSocketDisconnect

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore

APP = (DASHBOARD / 'app.js').read_bytes().decode('utf-8')


class _ScriptedWebSocket:
    cookies = {}

    def __init__(self, payloads, gap=0.0) -> None:
        self._payloads = [json.dumps(pth) for pth in payloads]
        self._gap = gap
        self.sent = []

    async def accept(self) -> None:
        pass

    async def close(self, code=None) -> None:
        pass

    async def send_text(self, value) -> None:
        self.sent.append(json.loads(value))

    async def receive_text(self):
        if self._payloads:
            if self._gap:
                await asyncio.sleep(self._gap)
            return self._payloads.pop(0)
        raise WebSocketDisconnect()


def _stub_turn(monkeypatch, rt_core, repo, invocations) -> None:
    patch_attr = monkeypatch.setattr
    patch_attr(main, '_CHAT_RUNTIME', rt_core)
    patch_attr(main, 'get_store', lambda: repo)
    patch_attr(main.cfgmod, 'gate_active', lambda: False)
    patch_attr(main.cfgmod, 'read_settings', lambda: {'model': {}})
    patch_attr(main, '_chat_provider', lambda _cfg: ('openrouter', 'api', 'test-key', 'test-model'))
    patch_attr(main, '_reasoning_level', lambda _cfg: 'off')
    patch_attr(main, 'build_system_prompt', lambda _brain, **_kw: 'system')
    patch_attr(main.channel_context, 'build_channel_block', lambda *a, **k: '')
    patch_attr(main, 'claude_engine', lambda **_kwargs: SimpleNamespace(session_id=None))
    patch_attr(main, 'log_conversation', lambda *a, **k: None)
    patch_attr(main.usage_store, 'record', lambda *a, **k: None)

    async def nothing_fn(*_args, **_kwargs) -> None:
        return None

    async def no_shrink(*_args, **_kwargs):
        return False

    async def stub_flow(*_args, **_kwargs):
        invocations.append(1)

        async def frames():
            await asyncio.sleep(0.02)
            yield {'type': 'text', 'content': 'answer'}

        return frames()

    patch_attr(main, '_schedule_cancel_action', nothing_fn)
    patch_attr(main, '_api_stream_mcp', stub_flow)
    patch_attr(main.compaction, 'maybe_compact', no_shrink)
    patch_attr(main.learn_feature, 'enqueue', nothing_fn)


async def _wait(predicate, ceiling_s=10.0):
    finish2 = time.monotonic() + ceiling_s
    while time.monotonic() < finish2:
        if predicate():
            return True
        await asyncio.sleep(0.01)
    return predicate()


def _acks(sock):
    return [handle for handle in sock.sent if handle.get('type') == 'chat_ack']


def test_resend_is_confirmed_once_and_runs_once(monkeypatch, tmp_path) -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        repo = SessionStore(tmp_path / 'conversations.db')
        invocations = []
        _stub_turn(monkeypatch, rt_core, repo, invocations)
        note = {
            'message': 'hello there',
            'brain': 'brain',
            'session_id': 's-ack',
            'client_msg_id': 'c1',
        }

        initial = _ScriptedWebSocket([note])
        await main.websocket_endpoint(initial)
        acks_val = _acks(initial)
        assert (
            acks_val and acks_val[0]['client_msg_id'] == 'c1' and acks_val[0]['dup'] is False
        ), initial.sent
        assert await _wait(
            lambda: rt_core.get_job('s-ack') is None and len(repo.get_messages('s-ack')) >= 2
        ), 'turn did not finish'

        other = _ScriptedWebSocket([note])
        await main.websocket_endpoint(other)
        acks_val = _acks(other)
        assert (
            acks_val and acks_val[0]['dup'] is True and acks_val[0]['running'] is False
        ), other.sent
        await asyncio.sleep(0.05)
        duties = [mat['role'] for mat in repo.get_messages('s-ack')]
        assert duties == ['user', 'assistant'], duties
        assert len(invocations) == 1, 'the resend ran the turn a second time'

    asyncio.run(situation())


def test_resend_while_active_is_dup_and_active(monkeypatch, tmp_path) -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        repo = SessionStore(tmp_path / 'conversations.db')
        invocations = []
        _stub_turn(monkeypatch, rt_core, repo, invocations)
        note = {
            'message': 'long job',
            'brain': 'brain',
            'session_id': 's-run',
            'client_msg_id': 'c2',
        }
        sock = _ScriptedWebSocket([note, note])
        await main.websocket_endpoint(sock)
        acks_val = _acks(sock)
        assert [a['dup'] for a in acks_val] == [False, True], sock.sent
        assert acks_val[1]['running'] is True
        assert not [
            handle for handle in sock.sent if handle.get('type') == 'error'
        ], 'a resend must not get the busy error'
        assert await _wait(lambda: rt_core.get_job('s-run') is None)
        assert [mat['role'] for mat in repo.get_messages('s-run')] == ['user', 'assistant']
        assert len(invocations) == 1

    asyncio.run(situation())


def test_note_without_id_is_same(monkeypatch, tmp_path) -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        repo = SessionStore(tmp_path / 'conversations.db')
        invocations = []
        _stub_turn(monkeypatch, rt_core, repo, invocations)
        sock = _ScriptedWebSocket([{'message': 'no id', 'brain': 'brain', 'session_id': 's-old'}])
        await main.websocket_endpoint(sock)
        assert not _acks(sock)
        assert await _wait(
            lambda: rt_core.get_job('s-old') is None and len(repo.get_messages('s-old')) >= 2
        )

    asyncio.run(situation())


def _fn(label):
    idx = APP.index(f'function {label}(')
    return APP[idx : APP.index('\n}\n', idx)]


def test_screen_holds_and_resends_until_receipt() -> None:
    dispatch = _fn('sendMessage')
    assert 'payload.client_msg_id = newSid();' in dispatch and '_trackUnacked(' in dispatch
    assert '_sendUnacked(_held)' in dispatch and '_dropUnacked(_held.id)' in dispatch
    assert '_dropDeadSocket()' in _fn('_sendUnacked') and 'ACK_WAIT_MS' in _fn('_sendUnacked')
    idx = APP.index('if (data.type === "hello") {')
    hello_val = APP[idx : APP.index('guiTinDutMang();', idx)]
    assert (
        hello_val.index('(data.running || []).forEach')
        < hello_val.index('_resendUnacked();')
        < hello_val.index('hideActivity()')
    )
    assert 'if (data.type === "chat_ack") { _onChatAck(data); return; }' in APP
    receipt = _fn('_onChatAck')
    assert '_dropUnacked(d.client_msg_id)' in receipt and 'openStoredSession(sid)' in receipt
    assert '_drawUnacked(id, ds);' in _fn('_veLaiPhien')
    assert '_unackedOverdue()' in _fn('_resumeSauNgu')
    assert '_unacked.filter(u => u.sid !== sid)' in _fn('stopCurrent')
    assert 'localStorage.setItem(UNACKED_KEY' in _fn('_saveUnacked')


if __name__ == '__main__':
    try:
        import pytest as _pytest_mod
    except ImportError:
        print('skipped: pytest is not installed')
        raise SystemExit(0)
    raise SystemExit(_pytest_mod.main([__file__, '-q']))
