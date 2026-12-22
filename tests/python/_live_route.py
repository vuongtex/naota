"""Runs the /ws/voice-live route offline: no network and no real Codex.

In server/main.py the route is one big async closure. Instead of starting the server, this harness
cuts that function (and the helpers it calls) out of the module source and executes it among
doubles: a provider that records every instruction from the route, a brain (`_voice_ask_naota`)
that only answers once the test allows it, a browser socket, and a real SessionStore living in a
temp folder.

    class CallTests(LiveRouteMixin, unittest.IsolatedAsyncioTestCase):
        async def test_answer_is_read(self):
            async def play(prov, h): ...
            prov, frames, asks, saved = await self.run_route(play, ['reply to brain call 0'])

`script(prov, h)` plays the call. The handle `h` offers:
  until(cond, what)   wait until cond() holds, or fail the test
  release(n)          allow brain call number n to return its answer
  asks, keys          the request text and engine key of each brain call, in order
  langs               the reply language fixed for each brain call (the language spoken)
  progress            n -> the `progress` callback handed to brain call n
  frames, inbox       frames the route sent to the browser / frames the browser sends up
  route               the running route task (await it to see the call finish)
  after_call          (sid, request, result, status) of every answer posted to chat afterwards
  kept                handoff jobs still running when the call ended, kept by the route
  late_sends          frames sent after the route closed the socket (must stay empty)
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: F401 - SERVER locates main.py
import ast
import asyncio
import contextlib
import json
import sys
import tempfile
import types
from pathlib import Path

import lang
import localefmt
import sessions
import voice_live

# Names the route reads from the `voice_live` module. A name the module no longer has is handed
# over as None, so a stale route shows up as wrong behaviour rather than an AttributeError here.
_ROUTE_NAMES = (
    'is_followup_ack',
    'is_same_request',
    'is_noop_result',
    'FOLLOWUP_ACK',
    'parallel_request',
    'is_progress_question',
    'status_line',
    'STATUS_FIRST_S',
    'STATUS_EVERY_S',
    'STATUS_TICK_S',
    'DEFERRED_ACK',
    'LATE_RESULT_WAIT_S',
    'is_about_attachment',
    'ATTACHMENT_ACK',
    'ATTACHMENT_GUARD_S',
)

# Module-level functions of the main.py family (MAIN_PARTS) that the route calls; they get compiled together with it.
_ROUTE_HELPERS = ('_live_call_lang',)


def route_tree():
    """An AST module with the helpers the route needs followed by `voice_live_ws`, decorators
    stripped."""
    wanted_route, helpers = None, []
    for node in ast.parse(main_family_source()).body:
        if isinstance(node, ast.AsyncFunctionDef) and node.name == 'voice_live_ws':
            wanted_route = wanted_route or node
        elif isinstance(node, ast.FunctionDef) and node.name in _ROUTE_HELPERS:
            helpers.append(node)
    if wanted_route is None:
        raise LookupError('voice_live_ws is no longer defined in the main.py family')
    wanted_route.decorator_list = []
    return ast.Module(body=[*helpers, wanted_route], type_ignores=[])


def _flags_use_after_close(method):
    """Wrap a provider coroutine so a call made after close() is noted in `after_close`: the
    route touching a provider it already closed is a bug the tests want to see."""

    async def wrapped(provider, *args, **kwargs):
        if provider.closed:
            provider.after_close.append(method.__name__)
        return await method(provider, *args, **kwargs)

    return wrapped


class FakeProvider:
    """A provider that behaves like ChatGPT Live. Built with `status_supported=False` it behaves
    like the rest (Gemini, OpenAI Realtime), which cannot speak a status line on their own."""

    name = 'chatgpt'
    model = ''
    transport = 'webrtc'
    wants_reconnect = False
    # Start values; a test or the route overrides them per instance.
    quiet = True
    closed = False

    def __init__(self, status_supported=True):
        self.q = asyncio.Queue()
        self.results = []
        self.acks = []
        self.status_calls = []
        self.readbacks = []
        self.after_close = []
        self.speaks_status = status_supported

    async def connect(self):
        return None

    async def restore_history(self, history):
        return None

    def supports_async_tools(self):
        return True

    async def close(self):
        self.closed = True

    @_flags_use_after_close
    async def send_tool_running(self, call_id, name):
        return None

    async def send_context(self, text):
        return None

    async def send_text(self, text):
        return None

    @_flags_use_after_close
    async def send_tool_result(self, call_id, name, result):
        self.results.append((call_id, result))

    @_flags_use_after_close
    async def send_tool_ack(self, call_id, name, text):
        self.acks.append((call_id, text))

    @_flags_use_after_close
    async def read_result(self, text):
        self.readbacks.append(text)

    async def wait_quiet(self, max_s):
        return True

    @_flags_use_after_close
    async def say_status(self, text):
        if self.speaks_status:
            self.status_calls.append(text)
        return self.speaks_status

    def is_quiet(self):
        return self.quiet

    async def events(self):
        # Putting None on the queue closes the event stream.
        while (event := await self.q.get()) is not None:
            yield event


class DeferringProvider(FakeProvider):
    """A provider that behaves like Gemini 3.1: every tool call needs an answer right away, and
    the real result follows later."""

    name = 'gemini'
    transport = 'pcm'

    def __init__(self, status_supported=True):
        super().__init__(status_supported)
        self.late = []
        self.waits = []

    def supports_async_tools(self):
        return False

    def defers_tool_results(self):
        return True

    async def wait_quiet(self, max_s):
        self.waits.append(max_s)
        while not self.is_quiet():
            await asyncio.sleep(0.01)
        return True

    @_flags_use_after_close
    async def send_late_result(self, text):
        self.late.append(text)


class _Call:
    """Everything one simulated call records, plus the brain double the route talks to."""

    def __init__(self, answers):
        self.answers = answers
        self.frames = []
        self.asks = []
        self.keys = []
        self.langs = []
        self.progress = {}
        self.after_call = []
        self.kept = []
        self.late_sends = []
        self.inbox = asyncio.Queue()
        self.gates = {}

    def gate(self, number):
        return self.gates.setdefault(number, asyncio.Event())

    def release(self, number):
        self.gate(number).set()

    def open_all(self):
        for event in self.gates.values():
            event.set()

    async def ask(self, req, conv_sid, brain, key='', progress=None, call_lang=''):
        number = len(self.asks)
        self.asks.append(req)
        self.keys.append(key)
        self.langs.append(call_lang)
        self.progress[number] = progress
        await self.gate(number).wait()
        return self.answers[number]

    async def posted_after_call(self, conv_sid, brain, request, result, status='done'):
        self.after_call.append((conv_sid, request, result, status))
        return True

    def socket_class(self):
        """A browser-socket class bound to this call (the route only ever builds one socket)."""
        call = self

        class BrowserSocket(_SocketBase):
            def __init__(self):
                super().__init__(call)

        return BrowserSocket


class _SocketBase:
    """The browser end of the websocket: frames from the route land in `call.frames`, and what
    the test puts on `call.inbox` is what the browser sends up."""

    closed = False

    def __init__(self, call):
        self._call = call

    async def accept(self):
        return None

    async def send_text(self, text):
        frame = json.loads(text)
        if self.closed:
            # Sending after the route closed the socket is a bug; record it, then fail like a
            # real websocket would.
            self._call.late_sends.append(frame)
            raise RuntimeError('send on a closed websocket')
        self._call.frames.append(frame)

    async def receive(self):
        return {'text': json.dumps(await self._call.inbox.get())}

    async def close(self):
        self.closed = True


def _route_namespace(call, socket_class, provider, store, folder, overrides, bg_timeout):
    """Globals the extracted route runs with: real stdlib and i18n modules, doubles for the rest."""
    live_names = {name: getattr(voice_live, name, None) for name in _ROUTE_NAMES}
    live_names.update(overrides)
    fake_live = types.SimpleNamespace(
        make_provider=lambda cfg, recognition_lang='vi-VN', memory_index='': provider,
        MEMORY_CHARS=4000,
        **live_names,
    )
    fake_config = types.SimpleNamespace(
        gate_active=lambda: False,
        read_settings=lambda: {'voice': {'live_provider': 'chatgpt'}},
    )
    fake_call_engine = types.SimpleNamespace(
        live_settings=lambda c: c, select_call_engine=lambda c: {'engine': 'live'}
    )
    return {
        'asyncio': asyncio,
        'json': json,
        'sys': sys,
        'WebSocket': socket_class,
        'Query': lambda x: x,
        'lang_mod': lang,
        'localefmt': localefmt,
        'cfgmod': fake_config,
        'voice_live': fake_live,
        'openai_oauth': types.SimpleNamespace(write_codex_auth=lambda: None),
        '_brain_memory_dir': lambda root: Path(folder),
        '_brain_root': lambda b: folder,
        '_fit_memory_index': lambda mem, cap=None: mem[:cap],
        '_voice_ask_naota': call.ask,
        'get_store': lambda: store,
        '_brain_key': lambda b: b,
        '_voice_persona': lambda session_id, b: None,
        'voice_call': fake_call_engine,
        '_voice_after_call': call.posted_after_call,
        # Handoffs still running at hang-up are kept; they post their answer to chat later.
        '_keep_voice_job': lambda s, task: call.kept.append(task),
        'VOICE_BG_TIMEOUT': bg_timeout,
    }


class LiveRouteMixin:
    provider_class = FakeProvider

    async def run_route(
        self, script, answers, status_supported=True, live_overrides=None, after_call_limit=600.0
    ):
        with tempfile.TemporaryDirectory() as directory:
            store = sessions.SessionStore(str(Path(directory) / 'sessions.db'))
            # Every sqlite handle (the writer and the per-thread readers) has to be closed before
            # the folder goes, or Windows refuses to delete it.
            with contextlib.closing(store):
                return await self._run_in(
                    store,
                    directory,
                    script,
                    answers,
                    status_supported,
                    live_overrides or {},
                    after_call_limit,
                )

    async def _run_in(
        self,
        sess_store,
        directory,
        script,
        answers,
        status_supported,
        live_overrides,
        after_call_limit,
    ):
        session_id = sess_store.get_or_create(None, brain='brain', engine='test', model='test')
        call = _Call(answers)
        provider = self.provider_class(status_supported)
        socket_class = call.socket_class()
        namespace = _route_namespace(
            call, socket_class, provider, sess_store, directory, live_overrides, after_call_limit
        )
        exec(compile(route_tree(), 'live-route', 'exec'), namespace)
        route = asyncio.ensure_future(
            namespace['voice_live_ws'](socket_class(), session_id, 'brain', 'vi-VN')
        )

        async def until(cond, what, tries=300):
            # Polls every 10 ms; `tries` checks that all come back false fail the test.
            for _attempt in range(tries - 1):
                if cond():
                    return
                await asyncio.sleep(0.01)
            if not cond():
                self.fail('waited too long for: ' + what)

        handle = types.SimpleNamespace(
            until=until,
            release=call.release,
            asks=call.asks,
            keys=call.keys,
            langs=call.langs,
            progress=call.progress,
            frames=call.frames,
            inbox=call.inbox,
            route=route,
            after_call=call.after_call,
            kept=call.kept,
            late_sends=call.late_sends,
        )
        try:
            await script(provider, handle)
        finally:
            # Hang up from both sides and unblock every brain call so the route can finish.
            await call.inbox.put({'type': 'stop'})
            await provider.q.put(None)
            call.open_all()
            await asyncio.wait_for(route, 5)
        return provider, call.frames, call.asks, list(sess_store.get_messages(session_id))
