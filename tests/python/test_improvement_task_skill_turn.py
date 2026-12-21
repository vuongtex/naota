"""The task skill snapshot over the life of an ordinary owner turn, driven with local SQL and
files only. No model receives a single request.

The central test lifts the real run_turn out of server/main.py via its AST and runs it around a
harmless _do_turn. That covers the owner wiring and the finally block. It says nothing about
engine selection, provider dispatch, native or HTTP propagation, or whether an account is ready.
"""

from _paths import ROOT, SERVER  # noqa: F401

import ast
import asyncio
import contextvars
import importlib
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import context_runtime as CR
from lazy_skill_runtime import LazySkillSource
import mcp_hub
import skill_router
import test_improvement_task_skill_scope as scope_tests
import turn_context as TC

SNAPSHOT_ON = {'context_runtime': {'task_skill_snapshot': {'enabled': True}}}
INERT_KEY = 'inert-unit-key-never-sent'
INERT_ANSWER = 'inert answer'
RECALL_OFF = {'recall': {'enabled': False}}

# Settings under which the snapshot stays off; the route is left as it is for each.
SNAPSHOT_OFF_SETTINGS = (
    {},
    {'context_runtime': {}},
    {'context_runtime': False},
    {'context_runtime': {'task_skill_snapshot': None}},
    {'context_runtime': {'task_skill_snapshot': {'enabled': False}}},
    {'context_runtime': {'task_skill_snapshot': {'enabled': 1}}},
    {'context_runtime': {'task_skill_snapshot': {'enabled': 'true'}}},
)
# Routes that bypass the snapshot although the setting is switched on.
ROUTES_WITHOUT_SNAPSHOT = (
    {'provider_kind': 'cli'},
    {'provider_kind': 'oauth'},
    {'tool_provider': False},
    {'hub_enabled': False},
    {'api_key': ''},
    {'api_key': None},
)


def ignore(*args, **kwargs):
    return None


def optional_module(name):
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError:
        return None


def compile_run_turn():
    """Compile main.run_turn by itself, without decorators, for a namespace full of stubs."""
    tree = ast.parse((ROOT / 'server' / 'main.py').read_text(encoding='utf-8'))
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == 'run_turn'
    ]
    if len(found) != 1:
        return found, None
    found[0].decorator_list = []
    lone_module = ast.fix_missing_locations(ast.Module(body=[found[0]], type_ignores=[]))
    return found, compile(lone_module, '<actual-main-run-turn>', 'exec')


class HeldWorker:
    """Three thread events that let a test hold a capture worker inside its call."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.finished = threading.Event()

    def wait_for_release(self, timeout_message):
        self.entered.set()
        if not self.release.wait(5):
            raise AssertionError(timeout_message)


class TaskSkillTurnTests(unittest.IsolatedAsyncioTestCase):
    new_turn = scope_tests.TaskSkillScopeTests.new_turn
    reset_turns = scope_tests.TaskSkillScopeTests.reset_turns
    close_scopes = scope_tests.TaskSkillScopeTests.close_scopes
    events = scope_tests.TaskSkillScopeTests.events

    def setUp(self):
        self.turn_module = optional_module('improvement_task_skill_turn')
        self.assertIsNotNone(self.turn_module, 'actual host task-skill turn lifecycle missing')
        scope_tests.TaskSkillScopeTests.setUp(self)
        self.lifecycle = self.turn_module.TaskSkillTurn()
        self.addCleanup(self.lifecycle.close)

    def start_arguments(self, token=None):
        return dict(
            provider_kind='api',
            tool_provider=True,
            hub_enabled=True,
            api_key=INERT_KEY,
            root=self.brain,
            turn_token=self.turn if token is None else token,
            runtime=self.runtime,
            trace=self.trace,
            assets_factory=lambda: self.assets,
        )

    async def start(self, settings=None, **overrides):
        arguments = {**self.start_arguments(), **overrides}
        return await self.lifecycle.start(
            SNAPSHOT_ON if settings is None else settings, **arguments
        )

    def assert_nothing_bound(self):
        self.assertIsNone(self.m.current(self.brain))

    def scope_events(self):
        return self.events('ordinary_task_skill_scope')

    async def cancel_twice_while_held(self, start_task, worker, pause, *pending_message):
        """Cancel twice while the worker is held, check the task waits, then let it go."""
        self.assertTrue(await asyncio.to_thread(worker.entered.wait, 3))
        # The caller gives up twice in a row; the worker still has to be waited for.
        for _ in range(2):
            start_task.cancel()
            await asyncio.sleep(pause)
        self.assertFalse(start_task.done(), *pending_message)
        self.assertFalse(worker.finished.is_set())
        worker.release.set()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(asyncio.shield(start_task), 3)
        self.assertTrue(worker.finished.is_set())

    async def settle(self, start_task, worker):
        worker.release.set()
        await asyncio.wait_for(asyncio.gather(start_task, return_exceptions=True), 5)

    async def test_snapshot_off_or_unsupported_route_never_imports_or_scans(
        self,
    ):
        combinations = [(settings, {}) for settings in SNAPSHOT_OFF_SETTINGS] + [
            (SNAPSHOT_ON, route) for route in ROUTES_WITHOUT_SNAPSHOT
        ]
        real_import = __import__

        def block_scope_import(name, *args, **kwargs):
            if name == 'improvement_task_skill_scope':
                raise AssertionError('disabled path imported scope')
            return real_import(name, *args, **kwargs)

        no_scan = AssertionError('disabled path scanned owner files')
        with (
            patch('builtins.__import__', side_effect=block_scope_import),
            patch.object(self.m, '_inventory', side_effect=no_scan),
        ):
            for settings, route in combinations:
                with self.subTest(settings=settings, changes=route):
                    result = await self.start(
                        settings,
                        assets_factory=lambda: self.fail('disabled path constructed M0'),
                        **route,
                    )
                    self.assertIsNone(result)
        self.assert_nothing_bound()
        self.assertEqual(self.scope_events(), [])

    async def test_api_turn_binds_on_the_event_loop_and_every_reader_shares_one_pin(self):
        use_skill = mcp_hub._builtin_tools('full', self.brain)[1]['naota_use_skill']['call']
        live = await self.start()
        self.assertIs(
            self.m.current(self.brain),
            live,
            'thread-local bind would not propagate to event loop',
        )
        no_projection = AssertionError('global task projection')
        with patch.object(self.registry, 'refresh_skills', side_effect=no_projection):
            loader = LazySkillSource(self.registry)
            decision = await asyncio.to_thread(loader.resolve, self.brain, 'report')
        self.assertEqual(decision.action, 'load')
        self.path.write_bytes(self.header + b'New mutable ordinary body.')
        with patch('skill_usage.bump') as bump:
            answer = await use_skill({'name': 'report'})
        self.assertEqual(answer, self.original.decode().replace('\r\n', '\n'))
        self.assertTrue(decision.context_item.source_ref.endswith(live.read('report').content_hash))
        self.assertEqual(
            skill_router.list_enabled_meta(self.brain, 'en')[0]['name'], 'English report'
        )
        self.assertEqual(len(self.events('ordinary_task_skill_asset')), 1)
        bump.assert_called_once_with(self.brain, 'report')

    async def test_close_can_run_twice_and_kills_contexts_copied_earlier(self):
        live = await self.start()
        copied_before_close = contextvars.copy_context()
        self.lifecycle.close()
        self.lifecycle.close()
        self.assert_nothing_bound()
        with self.assertRaises(self.m.ScopeUnavailable):
            copied_before_close.run(self.m.current, self.brain)
        self.assertTrue(live._closed)

    async def test_failed_scope_open_is_raised_and_nothing_is_bound(self):
        refusal = self.m.ScopeUnavailable('controlled-open-failure')
        with patch.object(self.m.TaskSkillScope, 'open', side_effect=refusal):
            with self.assertRaises(self.m.ScopeUnavailable):
                await self.start()
        self.assert_nothing_bound()
        self.assertEqual(self.scope_events(), [])

    async def test_store_factory_error_leaves_nothing_bound(self):
        def failing_factory():
            raise ValueError('controlled-factory-failure')

        with self.assertRaises(ValueError):
            await self.start(assets_factory=failing_factory)
        self.assert_nothing_bound()
        self.lifecycle.close()

    async def test_cancel_during_a_slow_open_waits_for_the_worker_then_closes_its_scope(
        self,
    ):
        worker = HeldWorker()
        captured = []
        genuine_open = self.m.TaskSkillScope.open

        def held_open(*args, **kwargs):
            opened = genuine_open(*args, **kwargs)
            captured.append(opened)
            try:
                worker.wait_for_release('test did not release actual capture thread')
                return opened
            finally:
                worker.finished.set()

        with patch.object(self.m.TaskSkillScope, 'open', side_effect=held_open):
            start_task = asyncio.create_task(self.start())
            try:
                await self.cancel_twice_while_held(
                    start_task, worker, 0.03, 'caller cancellation must not abandon capture worker'
                )
                self.assertEqual(len(captured), 1)
                self.assertTrue(
                    captured[0]._closed, 'cancelled start must retain and close returned owner'
                )
                with self.assertRaises(self.m.ScopeUnavailable):
                    captured[0].read('report')
                self.assert_nothing_bound()
            finally:
                await self.settle(start_task, worker)

    def run_turn_namespace(self, fake_do_turn, record_frame):
        """Replacements for each main.py global that run_turn reaches for."""
        return {
            'context_runtime': CR,
            'turn_context': TC,
            'asyncio': asyncio,
            'time': time,
            'TaskSkillTurn': self.turn_module.TaskSkillTurn,
            'improvement_task_skill_turn': self.turn_module,
            '_resonance_turn_agent': ignore,
            '_session_assistant': lambda *args: '',
            'store': SimpleNamespace(get_session=lambda *_: {}),
            'cfgmod': SimpleNamespace(read_settings=lambda: RECALL_OFF),
            'WEB_CHAT_PREFIX': 'web:',
            '_brain_root': lambda *_: str(self.brain),
            'luot_dang_chay': SimpleNamespace(
                bat_dau=lambda *a, **kw: 'fixture-job', ket_thuc=ignore
            ),
            'steer_inbox': SimpleNamespace(
                INBOX=SimpleNamespace(open=lambda *a: 'fixture-steer', close=lambda *a: [])
            ),
            '_engine_outcome_reset': ignore,
            '_do_turn': fake_do_turn,
            '_resonance_after_turn': ignore,
            '_record_quality_shadow': ignore,
            '_CONTEXT_RUNTIME': self.runtime,
            'send_raw': record_frame,
            '_engine_outcome_exception': ignore,
            '_engine_outcome_turn': ignore,
            'localefmt': SimpleNamespace(chu=lambda text, *_: text),
            'tien_trinh_nen': SimpleNamespace(bo_tag=ignore),
            '_engine_outcome_pop': lambda *_: {},
            '_CHAT_RUNTIME': SimpleNamespace(finish_job=ignore),
        }

    async def run_one_turn(self, run_turn_code, ending):
        """Run the real run_turn once, letting the fake _do_turn end as success, error or cancel."""
        scopes, frames, resets = [], [], []
        genuine_reset = TC.reset

        async def fake_do_turn(*args, **kwargs):
            handed_token = kwargs['_turn_token']
            self.assertIs(handed_token._binding, TC._CURRENT.get())
            self.assertIs(CR.current_trace(), self.trace)
            live = await kwargs['_task_skills'].start(
                SNAPSHOT_ON, **self.start_arguments(handed_token)
            )
            scopes.append(live)
            self.assertIs(self.m.current(self.brain), live)
            if ending == 'error':
                raise ValueError('controlled-turn-error')
            if ending == 'cancel':
                raise asyncio.CancelledError()
            return INERT_ANSWER

        async def record_frame(frame):
            frames.append(frame)

        def reset_only_after_close(token):
            self.assertTrue(
                scopes and scopes[0]._closed,
                'scope must close before actual host turn reset',
            )
            resets.append('turn_reset')
            genuine_reset(token)

        namespace = self.run_turn_namespace(fake_do_turn, record_frame)
        exec(run_turn_code, namespace)
        with patch.object(TC, 'reset', side_effect=reset_only_after_close):
            await namespace['run_turn'](
                'session-owner',
                'fixture request',
                str(self.brain),
                'fixture-tag',
                self.trace,
                user_mid=100,
                user_text='fixture request',
            )
        return scopes, frames, resets

    async def test_real_run_turn_hands_over_its_tokens_and_closes_the_scope_every_way(
        self,
    ):
        found, run_turn_code = compile_run_turn()
        self.assertEqual(len(found), 1)
        for ending in ('success', 'error', 'cancel'):
            with self.subTest(outcome=ending):
                if ending != 'success':
                    self.trace, self.turn = self.new_turn()
                scopes, frames, resets = await self.run_one_turn(run_turn_code, ending)
                self.assertEqual(resets, ['turn_reset'])
                self.assertTrue(scopes[0]._closed)
                self.assert_nothing_bound()
                self.assertEqual(frames[-1]['type'], 'turn_done')

    async def test_cancel_during_a_failing_capture_still_reports_the_cancel(self):
        worker = HeldWorker()

        def factory_failing_after_release():
            try:
                worker.wait_for_release('capture worker not released')
                raise ValueError('controlled-capture-failure-after-stop')
            finally:
                worker.finished.set()

        start_task = asyncio.create_task(self.start(assets_factory=factory_failing_after_release))
        try:
            await self.cancel_twice_while_held(start_task, worker, 0.02)
            self.assertFalse(self.lifecycle._starting)
            self.assert_nothing_bound()
        finally:
            await self.settle(start_task, worker)


if __name__ == '__main__':
    unittest.main()
