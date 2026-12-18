"""One message that fails on the server does not take the chat socket down.

    python tests/run.py chat_socket_message_error      (no network)

Seen in use: "Mất kết nối tới máy chủ. Đang nối lại..." for a whole afternoon, a
server restart did not help. The receive loop of /ws only caught
WebSocketDisconnect, so any error while taking a message ended the handler and
closed the socket. The page reconnected and its `hello` sent the unconfirmed
message again (it keeps it in localStorage until `chat_ack`), which failed the
same way: the socket died every 3 seconds, forever.

Pinned here:
  1. A message that raises gets a rejected `chat_ack` (the page stops resending
     it), an error and `turn_done` for its chat, and the same socket goes on to
     take the next message.
  2. A frame that is not JSON is skipped instead of closing the socket.
  3. The page gives a message back to the input box after a few sockets that
     never acked it, so no server bug can make it resend forever.
  4. A socket refused at the handshake makes the page ask /auth/status: an
     expired login shows the sign-in screen instead of "Mất kết nối" forever.
"""

from _paths import ROOT, SERVER, DASHBOARD  # noqa: E402,F401
import asyncio, json

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore

from test_chat_ack_resend import _ScriptedWebSocket, _stub_turn, _wait, _acks

program = (DASHBOARD / 'app.js').read_bytes().decode('utf-8')


def test_breaking_note_keeps_the_channel_sock(monkeypatch, tmp_path) -> None:
    async def situation() -> None:
        rt_core = ChatRuntime()
        repo = SessionStore(tmp_path / 'conversations.db')
        invocations = list()
        _stub_turn(monkeypatch, rt_core, repo, invocations)
        real_val = repo.get_or_create
        condition = {'failed': 0}

        def unstable(sid, *a, **k):
            if sid == 's-bad':
                condition['failed'] += 1
                raise OSError('disk went away')
            return real_val(sid, *a, **k)

        monkeypatch.setattr(repo, 'get_or_create', unstable)
        sock = _ScriptedWebSocket(
            [
                {'placeholder': True},
                {
                    'message': 'boom',
                    'brain': 'brain',
                    'session_id': 's-bad',
                    'client_msg_id': 'c-bad',
                },
                {
                    'message': 'fine',
                    'brain': 'brain',
                    'session_id': 's-ok',
                    'client_msg_id': 'c-ok',
                },
            ]
        )
        sock._payloads[0] = 'not json'  # a raw frame that is not JSON
        await main.websocket_endpoint(sock)  # must end on the scripted disconnect, not raise
        assert condition['failed'] == 1
        acks = {a['client_msg_id']: a for a in _acks(sock)}
        assert acks['c-bad'].get('rejected') is True and acks['c-bad']['dup'] is False, sock.sent
        assert acks['c-ok']['dup'] is False and not acks['c-ok'].get('rejected'), sock.sent
        broken = [handle for handle in sock.sent if handle.get('session_id') == 's-bad']
        assert [handle['type'] for handle in broken] == ['chat_ack', 'error', 'turn_done'], broken
        assert 'OSError' in broken[1]['content']
        assert await _wait(
            lambda: rt_core.get_job('s-ok') is None and len(repo.get_messages('s-ok')) >= 2
        ), 'the next message did not run'
        assert len(invocations) == 1

    asyncio.run(situation())


def _callable_obj(label):
    idx = program.index(f'function {label}(')
    return program[idx : program.index('\n}\n', idx)]


def test_screen_halts_retransmit_later_a_few_channels() -> None:
    assert 'u.tries = (u.tries || 0) + 1;' in _callable_obj('_sendUnacked')
    resend_val = _callable_obj('_resendUnacked')
    assert 'u.tries >= MAX_RESENDS' in resend_val
    assert 'window.t("app.ws_tin_loi")' in resend_val


def test_declined_greeting_probes_the_signin() -> None:
    idx = program.index('ws.onclose = (e) => {')
    onclose = program[idx : program.index('};', idx)]
    assert 'if (!_wsMoLuc) _checkLoginAfterRefusal();' in onclose
    verify = _callable_obj('_checkLoginAfterRefusal')
    assert '_fetchAuthStatus(1' in verify and 's.auth_required && !s.authed' in verify
    assert 'initAuthGate()' in verify


def test_created_text_is_in_both_tongues() -> None:
    for locale in ('vi', 'en'):
        entry = json.loads((DASHBOARD / 'i18n' / f'{locale}.json').read_text(encoding='utf-8'))
        assert entry.get('app.ws_tin_loi') and entry.get('app.ws_login_lost'), locale


if __name__ == '__main__':
    try:
        import pytest as _pytest_mod
    except ImportError:
        print('skipped: pytest is not installed')
        raise SystemExit(0)
    raise SystemExit(_pytest_mod.main([__file__, '-q']))
