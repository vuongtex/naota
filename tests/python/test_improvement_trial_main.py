"""Real application wiring: owner and CSRF gates, plus source-before-shutdown ordering."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import test_improvement_trial_service as fixtures
from fastapi.testclient import TestClient
import improvement_trial_service as S


class MainTrialTests(unittest.TestCase):
    def setUp(self):
        self.main = fixtures.fixtures.H
        self.assertTrue(
            hasattr(self.main, '_improvement_trial_service'), 'Owner trial main wiring is missing'
        )
        self.f = fixtures.DashboardServiceTests()
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.main = self.f.host
        self.stack = self.f.stack
        self.stack.enter_context(patch.object(self.main, '_IMPROVEMENT_TRIAL_SERVICE', None))
        self.stack.enter_context(patch.object(self.main, '_IMPROVEMENT_TRIAL_SHUTTING_DOWN', False))
        self.stack.enter_context(
            patch.object(self.main, '_resonance_store', return_value=self.f.assets.store)
        )
        self.client = TestClient(self.main.app)

    def test_cold_get_uses_existing_metadata_without_source_or_service_factories(self):
        with (
            patch.object(self.main.cfgmod, 'gate_active', return_value=False),
            patch.object(
                S, 'dashboard_host', side_effect=AssertionError('No source capture')
            ) as capture,
            patch.object(
                self.main, '_resonance_store', side_effect=AssertionError('No store initialization')
            ) as store,
            patch.object(
                S, 'OwnerTrialService', side_effect=AssertionError('No service initialization')
            ) as svc,
        ):
            for location in ('/improvement-contexts/missing', '/improvement-trials/missing'):
                reply = self.client.get(location, params={'brain': str(self.f.f.brain)})
                self.assertIn(reply.status_code, (403, 503), reply.text)
                self.assertNotIn('cli_path', reply.text)
            capture.assert_not_called()
            store.assert_not_called()
            svc.assert_not_called()
        self.assertIsNone(self.main._IMPROVEMENT_TRIAL_SERVICE)

    def test_api_token_cannot_replace_real_owner_session_for_any_new_route(self):
        endpoints = [
            (route.path, sorted(route.methods)[0])
            for route in self.main.app.routes
            if getattr(route, 'path', '').startswith(
                (
                    '/improvement-contexts',
                    '/improvement-trials',
                    '/improvement-contracts',
                    '/improvement-bundles',
                )
            )
            and getattr(route, 'name', '') != 'improvement_artifact_review'
        ]
        self.assertEqual(len(endpoints), 13)
        with (
            patch.object(self.main.cfgmod, 'gate_active', return_value=True),
            patch.object(self.main.cfgmod, 'valid_session', return_value=False),
            patch.object(self.main, '_token_ok', return_value=True),
            patch.object(
                S, 'dashboard_host', side_effect=AssertionError('Denied before source factory')
            ),
        ):
            for location, method in endpoints:
                location = (
                    location.replace('{experiment_id}', 'exp')
                    .replace('{trial_id}', 'trial')
                    .replace('{attempt}', '1')
                )
                reply = self.client.request(
                    method,
                    location,
                    headers={'Authorization': 'Bearer synthetic-full-token'},
                    content=b'malformed JSON',
                )
                self.assertEqual(reply.status_code, 403, (location, reply.text))
        self.assertIsNone(self.main._IMPROVEMENT_TRIAL_SERVICE)

    def test_existing_global_auth_and_csrf_still_precede_owner_trial_actions(self):
        with (
            patch.object(self.main.cfgmod, 'gate_active', return_value=True),
            patch.object(
                self.main.cfgmod,
                'valid_session',
                side_effect=lambda cookie: cookie == 'owner-cookie',
            ),
            patch.object(self.main, '_token_ok', return_value=False),
            patch.object(
                S, 'dashboard_host', side_effect=AssertionError('No capture on denied request')
            ),
        ):
            self.assertEqual(self.client.get('/improvement-trials/missing').status_code, 401)
            reply = self.client.post(
                '/improvement-trials',
                cookies={'naota_session': 'owner-cookie'},
                headers={'Origin': 'https://foreign.example'},
                json={'event_key': 'csrf-denied-event'},
            )
            self.assertEqual(reply.status_code, 403)
            self.assertEqual(reply.json()['blocked'], 'web_security')
        self.assertIsNone(self.main._IMPROVEMENT_TRIAL_SERVICE)

    def test_concurrent_explicit_factory_retains_one_actual_service_without_probes(self):
        actual = S.OwnerTrialService
        with patch.object(S, 'OwnerTrialService', wraps=actual) as constructor:
            with ThreadPoolExecutor(max_workers=3) as reservoir:
                svcs = list(
                    reservoir.map(lambda _: self.main._improvement_trial_service(), range(3))
                )
        self.assertTrue(all(value is svcs[0] for value in svcs))
        self.assertEqual(constructor.call_count, 1)
        self.assertIs(self.main._improvement_trial_active_service(), svcs[0])
        asyncio.run(self.main._shutdown_improvement_trials())
        with self.assertRaises(RuntimeError):
            self.main._improvement_trial_service()

    def test_trial_close_precedes_other_shutdown_lifetimes(self):
        seen = []

        async def trials():
            seen.append('trials')

        async def kanban():
            seen.append('kanban')

        async def mcp():
            seen.append('mcp')

        with (
            patch.object(self.main, '_shutdown_improvement_trials', new=trials),
            patch.object(self.main.tasks_feature, 'shutdown', new=kanban),
            patch.object(self.main.zalo_personal_channel, 'stop'),
            patch.object(self.main.owner_channels, 'ALL', []),
            patch.object(self.main.mcp_client.pool, 'close_all', new=mcp),
            patch.object(self.main.terminal.KHO, 'dong_het'),
        ):
            asyncio.run(self.main._shutdown_mcp_pool())
        self.assertEqual(seen[:3], ['trials', 'kanban', 'mcp'])

    def test_shutdown_does_not_block_event_loop_on_inflight_factory_lock(self):
        joined, release = threading.Event(), threading.Event()
        actual = S.OwnerTrialService

        def construct(host):
            joined.set()
            if not release.wait(6):
                raise AssertionError('Test constructor gate timed out')
            return actual(host)

        async def check():
            builder = asyncio.create_task(asyncio.to_thread(self.main._improvement_trial_service))
            self.assertTrue(await asyncio.to_thread(joined.wait, 5))
            # This timer only guards against a deadlock. The event loop has to yield while construction
            # holds the native lock, before the timer lets go.
            timer = threading.Timer(5, release.set)
            timer.start()
            closing = asyncio.create_task(self.main._shutdown_improvement_trials())
            try:
                await asyncio.sleep(0)
                self.assertFalse(
                    release.is_set(), 'Shutdown blocked its event loop on the factory lock'
                )
                self.assertFalse(closing.done())
            finally:
                release.set()
                timer.cancel()
                await builder
                await closing

        with patch.object(S, 'OwnerTrialService', side_effect=construct):
            asyncio.run(check())

    def test_repeated_shutdown_cancellation_waits_for_actual_service_close(self):
        svc = self.main._improvement_trial_service()

        async def check():
            joined, release = asyncio.Event(), asyncio.Event()
            initial = svc.close

            async def postponed_close():
                joined.set()
                await release.wait()
                return await initial()

            with patch.object(svc, 'close', side_effect=postponed_close):
                closing = asyncio.create_task(self.main._shutdown_improvement_trials())
                await asyncio.wait_for(joined.wait(), 5)
                closing.cancel()
                await asyncio.sleep(0)
                closing.cancel()
                await asyncio.sleep(0)
                self.assertFalse(closing.done())
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await closing
            self.assertTrue(svc._closed)
            self.assertTrue(svc.tasks._closed)
            with self.assertRaises(RuntimeError):
                self.main._improvement_trial_service()

        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
