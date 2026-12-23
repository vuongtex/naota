"""Live voice, offline: putting old turns back makes no sound, and a wake phrase reaches the
model as ordinary text. The /voice/live route is also driven once with stand-ins to prove a
reply that never got its "done" frame is still saved when the call is closed.
"""

from _paths import main_family_source  # noqa: E402  (main.py cùng các module tách ra từ nó)
import ast
import asyncio
import json
import tempfile
import types
import unittest
from pathlib import Path

import sessions
import voice_live as vl

WAKE_REQUEST = 'Naota tìm thông tin dự án Alpha'
EARLIER_CHAT = (
    {'role': 'user', 'content': 'tên dự án là Alpha'},
    {'role': 'assistant', 'content': 'Em nhớ rồi.'},
)
UNFINISHED_LINE = {
    'type': 'transcript',
    'role': 'assistant',
    'text': 'Latest answer',
    'final': False,
}


def capture_sends(provider):
    """Swap the provider's websocket `_send` for one that only records; return the record."""
    outbox = []

    async def collect(message):
        outbox.append(message)

    provider._send = collect
    return outbox


def load_live_route(namespace):
    """Compile `voice_live_ws` from server/main.py into `namespace`, minus its FastAPI decorator."""
    module = ast.parse(main_family_source())
    route = next(
        node
        for node in module.body
        if isinstance(node, ast.AsyncFunctionDef) and node.name == 'voice_live_ws'
    )
    route.decorator_list = []
    code = compile(ast.Module(body=[route], type_ignores=[]), 'live-route', 'exec')
    exec(code, namespace)
    return namespace['voice_live_ws']


class SingleLineProvider:
    """Says one assistant line that never finishes, then holds the call open indefinitely."""

    name = 'gpt-live'
    model = 'test'
    wants_reconnect = False

    def __init__(self, calls):
        self.calls = calls

    async def connect(self):
        self.calls.append('connect')

    async def restore_history(self, history):
        self.calls.append('history')
        self.history = history

    def supports_async_tools(self):
        return True

    async def close(self):
        self.calls.append('close')

    async def events(self):
        yield dict(UNFINISHED_LINE)
        await asyncio.Event().wait()


class StopAfterTranscriptSocket:
    """Browser-side socket stand-in: it asks to stop as soon as one transcript frame arrives."""

    def __init__(self, calls):
        self.calls = calls
        self.frames = []
        self.transcript_seen = asyncio.Event()

    async def accept(self):
        return None

    async def send_text(self, text):
        frame = json.loads(text)
        self.frames.append(frame)
        if frame['type'] == 'ready':
            self.calls.append('ready')
        if frame['type'] == 'transcript':
            self.transcript_seen.set()

    async def receive(self):
        await self.transcript_seen.wait()
        return {'text': '{"type":"stop"}'}

    async def close(self):
        return None


def stand_in_globals(provider, store):
    """What voice_live_ws looks up in main.py's globals, each one replaced by a tiny fake."""
    settings = types.SimpleNamespace(gate_active=lambda: False, read_settings=lambda: {})
    call_engine = types.SimpleNamespace(
        live_settings=lambda config, path: config,
        current=lambda config: {'engine': 'live'},
    )
    return {
        'asyncio': asyncio,
        'json': json,
        'WebSocket': StopAfterTranscriptSocket,
        'Query': lambda default: default,
        'cfgmod': settings,
        'voice_live': types.SimpleNamespace(make_provider=lambda *args, **kwargs: provider),
        'call_route_wiring': call_engine,
        'get_store': lambda: store,
        '_brain_key': lambda brain: brain,
    }


class LiveFocusTests(unittest.IsolatedAsyncioTestCase):
    async def test_closing_saves_the_unfinished_reply(self):
        with tempfile.TemporaryDirectory() as folder:
            store = sessions.SessionStore(str(Path(folder) / 'sessions.db'))
            session_id = store.get_or_create(None, brain='brain', engine='test', model='test')
            store.append_message(session_id, 'user', 'Câu hỏi trước')
            calls = []
            route = load_live_route(stand_in_globals(SingleLineProvider(calls), store))
            try:
                await route(StopAfterTranscriptSocket(calls), session_id, 'brain', 'vi-VN')
                self.assertEqual(calls[:3], ['connect', 'history', 'ready'])
                saved = [message['content'] for message in store.get_messages(session_id)]
                self.assertEqual(saved, ['Câu hỏi trước', 'Latest answer'])
            finally:
                store._conn.close()

    async def test_gpt_history_frames_stay_bounded(self):
        live = vl.GPTLive('unused')
        long_old_turn = {'role': 'user', 'content': 'old ' * 500}
        latest_turn = {'role': 'assistant', 'content': 'LATEST_CONTEXT'}
        frames = live.history_messages([long_old_turn, latest_turn])
        self.assertIn('LATEST_CONTEXT', frames[-1]['content'])
        for frame in frames:
            content = frame['content']
            self.assertLessEqual(len(content), vl.GPT_LIVE_APPEND_MAX)
            # Each frame: a header line first, then exactly one turn encoded as JSON.
            body = content.split('\n', 1)[1]
            self.assertIn(json.loads(body)['role'], ('user', 'assistant'))

    async def test_gpt_wake_phrase_becomes_request(self):
        live = vl.GPTLive('unused')
        await live.send_text(WAKE_REQUEST)
        delegation = {
            'type': 'session.delegation.created',
            'delegation': {'target': 'client', 'id': 'task'},
        }
        tool_call = live.translate(delegation)[-1]
        self.assertEqual(tool_call['args']['request'], WAKE_REQUEST)

    async def test_history_trimmed_to_budget_user_only(self):
        live = vl.OpenAIRealtime('unused')
        outbox = capture_sends(live)
        oversized = [{'role': 'user', 'content': 'x' * 3000}] * 30
        await live.restore_history([{'role': 'system', 'content': 'not history'}] + oversized)
        self.assertLessEqual(len(outbox), 12)
        texts = [message['item']['content'][0]['text'] for message in outbox]
        self.assertLessEqual(sum(map(len, texts)), 8000)
        self.assertTrue(all(message['item']['role'] == 'user' for message in outbox))

    async def test_openai_wake_phrase_asks_one_response(self):
        live = vl.OpenAIRealtime('unused')
        outbox = capture_sends(live)
        await live.send_text('Naota, nói tiếp nhé')
        kinds = [message['type'] for message in outbox]
        self.assertEqual(kinds, ['conversation.item.create', 'response.create'])
        first_part = outbox[0]['item']['content'][0]
        self.assertEqual(first_part['text'], 'Naota, nói tiếp nhé')

    async def test_restore_is_silent_for_each_provider(self):
        def check_gemini(outbox):
            content = outbox[0]['clientContent']
            self.assertFalse(content['turnComplete'])
            self.assertEqual(content['turns'][1]['role'], 'model')

        def check_openai(outbox):
            assistant_item = outbox[1]['item']
            self.assertEqual(assistant_item['role'], 'assistant')
            self.assertEqual(assistant_item['content'][0]['type'], 'output_text')

        def check_gpt(outbox):
            self.assertEqual(outbox[0]['type'], 'session.thinking.append')

        checks = (
            (vl.GeminiLive, check_gemini),
            (vl.OpenAIRealtime, check_openai),
            (vl.GPTLive, check_gpt),
        )
        for provider_class, provider_check in checks:
            with self.subTest(provider=provider_class.name):
                live = provider_class('unused')
                outbox = capture_sends(live)
                await live.restore_history(list(EARLIER_CHAT))
                dumped = json.dumps(outbox, ensure_ascii=False)
                self.assertIn('Alpha', dumped)
                self.assertNotIn('response.create', dumped)
                provider_check(outbox)


if __name__ == '__main__':
    unittest.main()
