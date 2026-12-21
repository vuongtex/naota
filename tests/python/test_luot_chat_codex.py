"""A REAL chat turn through the Codex branch (ChatGPT plan) must reach its end, not die halfway.

Run with `python tests/run.py luot_chat_codex`.

This test runs the branch instead of grepping it, because a single line in an older build broke
every chat turn for people on the ChatGPT plan. The nested `_consume_codex` added to `_ctx_in`
without declaring it `nonlocal`, so as soon as Codex finished its answer Python raised

    UnboundLocalError: cannot access local variable '_ctx_in'

The owner watched the answer stream in, then saw it replaced by "Lỗi xử lý", and the turn never
made it into history. CI and every text-matching test stayed green: the code was valid Python and
the three `_ctx_in +=` lines the old test counted were all still present. Only EXECUTING the branch
reveals the bug.

So a fake WebSocket and a fake Codex CLI carry one complete turn through
`main.websocket_endpoint`, the same route the dashboard uses, and three things that bug broke are
verified:
  1. No `error` packet at all.
  2. One `response` packet carrying the input token count (`ctx_in`), proving the counter ran.
  3. The answer is SAVED in the session store (`_persist_turn` runs after the point where the bug
     crashed, so the turn used to disappear from history).

test_codex_tien_do.py uses this module as its harness: it replaces `FakeCodexCli` with a subclass
and calls `run_one_turn`, so both names must stay.
"""

import _paths  # noqa: F401
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-codex-'))

from fastapi import WebSocketDisconnect  # noqa: E402

import main  # noqa: E402
from chat_runtime import ChatRuntime  # noqa: E402
from sessions import SessionStore  # noqa: E402

SESSION_ID = 'phien-codex'
ANSWER = 'Vâng anh, Naota đây.'
CODEX_THREAD = 'thread-codex-1'
FAKE_MODEL = 'gpt-5.6-luna'
GREETING = {'message': 'Chào buổi chiều naota', 'brain': 'brain', 'session_id': SESSION_ID}
POLL_SECONDS = 0.02
failed_labels = []


def record(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failed_labels.append(label)


async def wait_until(condition, attempts):
    """Poll `condition` every POLL_SECONDS, at most `attempts` times; True once it holds."""
    for _attempt in range(attempts):
        if condition():
            return True
        await asyncio.sleep(POLL_SECONDS)
    return False


class OneMessageSocket:
    """Hands over ONE message, then holds the connection until the turn is done.

    Holding matters: a turn's packets travel through _CHAT_RUNTIME to the clients SUBSCRIBED at
    that moment, and disconnecting unsubscribes immediately. The turn would still run and be
    saved, yet nothing would arrive here to inspect.
    """

    cookies = {}

    def __init__(self, payload):
        self._pending = json.dumps(payload)
        self.received = []

    async def accept(self):
        """Handshake: nothing to negotiate."""

    async def close(self, code=None):
        """Nothing to release."""

    async def send_text(self, text):
        self.received.append(json.loads(text))

    def turn_done(self):
        return any(packet.get('type') == 'turn_done' for packet in self.received)

    async def receive_text(self):
        if self._pending is not None:
            message, self._pending = self._pending, None
            return message
        # 400 polls is about 8 seconds, ample even on a slow CI machine.
        await wait_until(self.turn_done, 400)
        raise WebSocketDisconnect()


class FakeCodexCli:
    """Only the surface the Codex branch of _do_turn uses."""

    def __init__(self, cwd=None, model=None, tag=None, instructions=None):
        self.session_id, self.profile, self.extra_config = None, None, []

    def is_available(self):
        return True

    async def query(self, prompt):
        # Codex sometimes reconnects mid-turn on its own (seen in practice); the owner must see
        # that as a status line, never as an error.
        yield {
            'type': 'retry',
            'content': 'Reconnecting... 2/5 (stream disconnected before '
            'completion: websocket closed by server before response.completed)',
        }
        yield {'type': 'text', 'content': ANSWER}
        yield {
            'type': 'final',
            'content': ANSWER,
            'session_id': CODEX_THREAD,
            'tokens_in': 1234,
            'tokens_out': 56,
        }


def _nothing(*_args, **_kwargs):
    return None


async def _nothing_async(*_args, **_kwargs):
    return None


def _replacements(runtime, store):
    """(owner, attribute, stand-in) for everything around the Codex branch itself."""
    # FakeCodexCli is looked up when this runs, so a harness that swapped it gets its own class.
    return [
        (main, '_CHAT_RUNTIME', runtime),
        (main, 'get_store', lambda: store),
        (main.cfgmod, 'gate_active', lambda: False),
        (main.cfgmod, 'read_settings', lambda: {'model': {}}),
        (main, '_chat_provider', lambda _cfg: ('openai-oauth', 'oauth', '', FAKE_MODEL)),
        (main, '_reasoning_level', lambda _cfg: 'off'),
        (main, '_codex_safe_model', lambda model: model or FAKE_MODEL),
        (main, 'build_system_prompt', lambda *a, **k: 'system'),
        (main.channel_context, 'build_channel_block', lambda *a, **k: ''),
        (main, 'claude_engine', lambda **_kw: SimpleNamespace(session_id=None)),
        (main, 'CodexCLI', FakeCodexCli),
        (main, '_apply_codex_hub', _nothing),
        (main.openai_oauth, 'write_codex_auth', _nothing),
        (main, '_schedule_registry_discovery_shadow', _nothing),
        (main, 'log_conversation', _nothing),
        (main.usage_store, 'record', _nothing),
        (main, '_schedule_cancel_action', _nothing_async),
        (main.learn_feature, 'enqueue', _nothing_async),
    ]


def run_one_turn(monkeypatch, tmpdir):
    """Send one chat message through websocket_endpoint and return (socket, session store)."""
    chat_runtime = ChatRuntime()
    store = SessionStore(tmpdir / 'conversations.db')
    socket = OneMessageSocket(GREETING)
    for owner, attribute, stand_in in _replacements(chat_runtime, store):
        monkeypatch.setattr(owner, attribute, stand_in)

    async def drive():
        await main.websocket_endpoint(socket)
        # The job outlives the socket; let it finish before returning.
        await wait_until(lambda: chat_runtime.get_job(SESSION_ID) is None, 60)

    asyncio.run(drive())
    return socket, store


def _reconnect_notice(packet):
    content = packet.get('content') or ''
    return packet.get('type') == 'status' and 'kết nối lại' in content and '2/5' in content


def check_codex_turn(monkeypatch, tmp_path):
    socket, store = run_one_turn(monkeypatch, tmp_path)
    packets = socket.received

    def packets_of(kind):
        return [packet for packet in packets if packet.get('type') == kind]

    errors = packets_of('error')
    record('the Codex turn finishes without a single error packet', not errors)
    if errors:
        print('     -> ' + str(errors[0].get('content'))[:200])

    responses = packets_of('response')
    record("exactly one 'response' packet arrives", len(responses) == 1)
    if responses:
        response = responses[0]
        record('the response holds the expected answer', response.get('content') == ANSWER)
        record('the response says the engine was codex', response.get('engine') == 'codex')
        # 1234 is the tokens_in of the fake final; it only shows up when the `_ctx_in += ...`
        # line ran, the exact line that used to raise UnboundLocalError.
        record('the input token count is added up (ctx_in = 1234)', response.get('ctx_in') == 1234)
        record('the turn notes which path it went down', bool(response.get('ctx_path')))

    # The answer must be PERSISTED. _persist_turn sits AFTER the old crash point, so with the bug
    # the turn was lost from history although its text had been shown.
    history = store.get_messages(SESSION_ID)
    record(
        'the turn is stored with the question and the answer',
        [message['role'] for message in history] == ['user', 'assistant'],
    )
    record('the stored content is the answer', bool(history) and history[-1]['content'] == ANSWER)
    session = store.get_session(SESSION_ID) or {}
    record(
        'the Codex thread is kept so the next turn can resume it',
        session.get('codex_thread_id') == CODEX_THREAD,
    )
    record('text was streamed before the turn closed', bool(packets_of('stream')))
    record(
        "Codex's own reconnect appears as a status line (attempt 2/5)",
        any(_reconnect_notice(packet) for packet in packets),
    )


def test_luot_chat_codex_khong_no(monkeypatch, tmp_path):
    check_codex_turn(monkeypatch, tmp_path)
    assert not failed_labels, failed_labels


class MiniMonkeypatch:
    """Enough of pytest's monkeypatch for running this file without pytest."""

    def __init__(self):
        self._originals = []

    def setattr(self, target, name, value):
        self._originals.append((target, name, getattr(target, name)))
        setattr(target, name, value)

    def undo(self):
        for target, name, original in reversed(self._originals):
            setattr(target, name, original)
        self._originals.clear()


if __name__ == '__main__':
    # CI launches each file as a plain script. Without pytest, a small monkeypatch and a temp
    # folder take its place so the turn really runs instead of exiting 0 having checked nothing.
    patcher = MiniMonkeypatch()
    try:
        check_codex_turn(patcher, Path(tempfile.mkdtemp(prefix='naota-codex-run-')))
    finally:
        patcher.undo()
    print(('\nFAILED: ' + ', '.join(failed_labels)) if failed_labels else '\nAll passed')
    sys.exit(1 if failed_labels else 0)
