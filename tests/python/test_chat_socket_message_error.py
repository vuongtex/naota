"""A chat message that blows up on the server must not take the chat socket down with it.

    python tests/run.py chat_socket_message_error      (works offline)

What was reported: "Mất kết nối tới máy chủ. Đang nối lại..." all afternoon, and restarting the
server did not help. The /ws receive loop only caught WebSocketDisconnect, so any other error while
a message was being taken in ended the handler and closed the socket. The page reconnected, its
`hello` resent the message that was still waiting in localStorage for its `chat_ack`, the message
failed once more, and the socket went down every 3 seconds without end.

Held in place here:
  1. A message that raises is answered with a `chat_ack` flagged rejected (so the page stops
     resending it), then an error and a `turn_done` for its chat, and the same socket keeps
     serving the next message.
  2. A frame that is not valid JSON is skipped without closing the socket.
  3. After a message stays unacknowledged across a few sockets, the page puts it back in the
     input box, so a server bug cannot cause endless resending.
  4. If the handshake itself is refused, the page checks /auth/status, and an expired login
     brings up the sign-in screen instead of an endless "Mất kết nối".
"""

from _paths import DASHBOARD  # noqa: F401 - the import also puts server/ on sys.path
import asyncio
import importlib.util
import json
import sys

import main
from chat_runtime import ChatRuntime
from sessions import SessionStore

from test_chat_ack_resend import _acks, _ScriptedWebSocket, _stub_turn, _wait

APP_JS = (DASHBOARD / 'app.js').read_bytes().decode('utf-8')
BROKEN_SESSION = 's-bad'


def acked_frame(text, session_id, client_id):
    return {'message': text, 'brain': 'brain', 'session_id': session_id, 'client_msg_id': client_id}


def app_function(name):
    """Source of the top-level app.js function `name`, up to its closing brace."""
    head = APP_JS.index(f'function {name}(')
    return APP_JS[head : APP_JS.index('\n}\n', head)]


def make_session_lookup_fail(monkeypatch, store, counter):
    """Let store.get_or_create raise for BROKEN_SESSION alone, noting every failure in `counter`."""
    real_lookup = store.get_or_create

    def get_or_create(session_id, *args, **kwargs):
        if session_id == BROKEN_SESSION:
            counter.append(session_id)
            raise OSError('disk went away')
        return real_lookup(session_id, *args, **kwargs)

    monkeypatch.setattr(store, 'get_or_create', get_or_create)


async def failing_message_scenario(monkeypatch, tmp_path) -> None:
    runtime = ChatRuntime()
    store = SessionStore(tmp_path / 'conversations.db')
    turns = []
    _stub_turn(monkeypatch, runtime, store, turns)
    lookup_failures = []
    make_session_lookup_fail(monkeypatch, store, lookup_failures)

    sock = _ScriptedWebSocket(
        [
            {'placeholder': True},
            acked_frame('boom', BROKEN_SESSION, 'c-bad'),
            acked_frame('fine', 's-ok', 'c-ok'),
        ]
    )
    # Replace the first queued frame with raw text that does not parse as JSON.
    sock._payloads[0] = 'not json'

    # On the scripted disconnect the endpoint must return cleanly instead of raising.
    await main.websocket_endpoint(sock)

    assert len(lookup_failures) == 1
    ack_for = {ack['client_msg_id']: ack for ack in _acks(sock)}
    rejected, accepted = ack_for['c-bad'], ack_for['c-ok']
    assert rejected.get('rejected') is True and rejected['dup'] is False, sock.sent
    assert accepted['dup'] is False and not accepted.get('rejected'), sock.sent
    broken_chat = [frame for frame in sock.sent if frame.get('session_id') == BROKEN_SESSION]
    assert [frame['type'] for frame in broken_chat] == [
        'chat_ack',
        'error',
        'turn_done',
    ], broken_chat
    assert 'OSError' in broken_chat[1]['content']
    assert await _wait(
        lambda: runtime.get_job('s-ok') is None and len(store.get_messages('s-ok')) >= 2
    ), 'the next message did not run'
    assert len(turns) == 1


def test_failing_message_keeps_the_socket(monkeypatch, tmp_path) -> None:
    asyncio.run(failing_message_scenario(monkeypatch, tmp_path))


def test_page_stops_resending_after_a_few_sockets() -> None:
    assert 'entry.tries = (entry.tries || 0) + 1;' in app_function('transmitUnacked')
    resend = app_function('resendPending')
    assert 'entry.tries >= RESEND_LIMIT' in resend
    # Given up: the text goes back in the box and the page says why.
    assert 'putBackInBox(' in resend
    assert "own.some(givenUp) ? 'app.ws_tin_loi'" in resend


def test_refused_handshake_checks_the_login() -> None:
    onclose_at = APP_JS.index('chatSocket.onclose = (ev) => {')
    onclose = APP_JS[onclose_at : APP_JS.index('};', onclose_at)]
    assert 'if (!socketOpenedAt) recheckLoginAfterRefusal();' in onclose
    recheck = app_function('recheckLoginAfterRefusal')
    assert 'fetchAuthState(1' in recheck and 'str.auth_required && !str.authed' in recheck
    assert 'setupAuthGate()' in recheck


def test_new_text_is_in_both_languages() -> None:
    for lang in ('vi', 'en'):
        words = json.loads((DASHBOARD / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
        assert words.get('app.ws_tin_loi') and words.get('app.ws_login_lost'), lang


if __name__ == '__main__':
    if importlib.util.find_spec('pytest') is None:
        print('skipped: pytest is not installed')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
