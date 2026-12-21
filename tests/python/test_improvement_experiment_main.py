"""Experiment wiring in the real main app: auth gate, lazy shared services, shutdown order."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import unittest
from unittest import mock

from fastapi import testclient
import test_improvement_trial_service as trial_service_fixture

EXPERIMENT_ROUTE_PREFIXES = (
    '/improvement-experiments',
    '/improvement-comparison-reports',
    '/improvement-operations',
)
EXPECTED_ROUTE_COUNT = 34
_EXPERIMENT_PATH = '/improvement-experiments/{experiment_id}'
NEWER_ROUTES = {
    (f'{_EXPERIMENT_PATH}/view-freeze', 'POST'),
    (f'{_EXPERIMENT_PATH}/view-evidence', 'POST'),
    (f'{_EXPERIMENT_PATH}/views/{{comparison_id}}', 'GET'),
    (f'{_EXPERIMENT_PATH}/compose-outcomes', 'GET'),
}
ALL_ID_PLACEHOLDERS = ('{experiment_id}', '{report_id}', '{candidate_id}', '{operation_id}')
POST_ID_PLACEHOLDERS = ('{experiment_id}', '{candidate_id}', '{operation_id}')
COLD_GET_PATHS = (
    '/improvement-experiments',
    '/improvement-experiments/missing',
    '/improvement-comparison-reports/missing',
    '/improvement-experiments/missing/preparation',
    '/improvement-experiments/missing/operations',
    '/improvement-operations/missing',
    '/improvement-candidates/missing/semantic-history',
    '/improvement-experiments/missing/views/missing',
    '/improvement-experiments/missing/compose-consents',
    '/improvement-experiments/missing/compositions',
    '/improvement-experiments/missing/policy',
    '/improvement-experiments/missing/compose-outcomes',
)
# Every test begins with no service built yet and no shutdown under way.
FRESH_MODULE_STATE = (
    ('_IMPROVEMENT_TRIAL_SERVICE', None),
    ('_IMPROVEMENT_EXPERIMENT_SERVICE', None),
    ('_IMPROVEMENT_TRIAL_SHUTTING_DOWN', False),
)


def fill_placeholders(path, placeholders):
    for placeholder in placeholders:
        path = path.replace(placeholder, 'invalid')
    return path


def _forbid(target, attribute, message):
    return mock.patch.object(target, attribute, side_effect=AssertionError(message))


class MainExperimentTests(unittest.TestCase):
    def setUp(self):
        self.main = trial_service_fixture.fixtures.H
        self.assertTrue(
            hasattr(self.main, '_improvement_experiment_service'),
            'Experiment main wiring is absent',
        )
        self.dashboard = trial_service_fixture.DashboardServiceTests()
        self.dashboard.setUp()
        self.addCleanup(self.dashboard.doCleanups)
        self.stack = self.dashboard.stack
        for attribute, value in FRESH_MODULE_STATE:
            self.stack.enter_context(mock.patch.object(self.main, attribute, value))
        store = self.dashboard.assets.store
        self.stack.enter_context(
            mock.patch.object(self.main, '_resonance_store', return_value=store)
        )
        self.client = testclient.TestClient(self.main.app)

    def assert_services_unbuilt(self, *, trial_too=True):
        self.assertIsNone(self.main._IMPROVEMENT_EXPERIMENT_SERVICE)
        if trial_too:
            self.assertIsNone(self.main._IMPROVEMENT_TRIAL_SERVICE)

    def experiment_routes(self):
        found = []
        for route in self.main.app.routes:
            path = getattr(route, 'path', '')
            if path.startswith(EXPERIMENT_ROUTE_PREFIXES) or path.endswith('/semantic-history'):
                found.append((route.path, sorted(route.methods)[0]))
        return found

    def test_all_experiment_routes_deny_token_before_factories_and_preserve_csrf(self):
        routes = self.experiment_routes()
        self.assertEqual(len(routes), EXPECTED_ROUTE_COUNT)
        self.assertTrue(NEWER_ROUTES <= set(routes))
        cfg = self.main.cfgmod

        # An API token on its own is turned away on every route before the store is opened.
        with (
            mock.patch.object(cfg, 'gate_active', return_value=True),
            mock.patch.object(cfg, 'valid_session', return_value=False),
            mock.patch.object(self.main, '_token_ok', return_value=True),
            _forbid(self.main, '_resonance_store', 'Denied before store'),
        ):
            bearer = {'Authorization': 'Bearer synthetic-token'}
            for template, method in routes:
                path = fill_placeholders(template, ALL_ID_PLACEHOLDERS)
                reply = self.client.request(method, path, headers=bearer, content=b'invalid')
                self.assertEqual(reply.status_code, 403, (path, reply.text))

        # A genuine owner cookie arriving from another origin is stopped as cross-site.
        with (
            mock.patch.object(cfg, 'gate_active', return_value=True),
            mock.patch.object(
                cfg, 'valid_session', side_effect=lambda cookie: cookie == 'owner-cookie'
            ),
            mock.patch.object(self.main, '_token_ok', return_value=False),
        ):
            self.assertEqual(self.client.get('/improvement-experiments').status_code, 401)
            post_templates = [template for template, method in routes if method == 'POST']
            for template in post_templates:
                path = fill_placeholders(template, POST_ID_PLACEHOLDERS)
                reply = self.client.post(
                    path,
                    cookies={'naota_session': 'owner-cookie'},
                    headers={'Origin': 'https://foreign.example'},
                    json={'event_key': 'csrf-denied-event'},
                )
                self.assertEqual(reply.status_code, 403, path)
                self.assertEqual(reply.json()['blocked'], 'web_security', path)
        self.assert_services_unbuilt(trial_too=False)

    def test_cold_metadata_does_not_construct_experiment_or_attempt_run_service(self):
        brain = {'brain': str(self.dashboard.f.brain)}
        with (
            mock.patch.object(self.main.cfgmod, 'gate_active', return_value=False),
            _forbid(self.main, '_resonance_store', 'Cold GET cannot initialize store'),
        ):
            for path in COLD_GET_PATHS:
                reply = self.client.get(path, params=brain)
                self.assertIn(reply.status_code, (200, 403, 503), reply.text)
                self.assertNotIn('cli_path', reply.text)
        self.assert_services_unbuilt()

    def test_registered_compose_revoke_uses_existing_writer_after_cold_scope(self):
        import improvement_store as IM
        import test_improvement_compose_permissions as permissions

        consent = permissions.ComposePermissionTests()
        consent.setUp()
        self.addCleanup(consent.doCleanups)
        consent.saved = consent.authorize()
        consent.assets.set_policy(
            consent.owner, 'off', expected_version=0, event_key='main-off-before-compose-revoke'
        )
        cold_reads, writer_opens = [], []

        def read_existing(path, blobs):
            cold_reads.append(path)
            return IM.read_existing(consent.store.path, consent.assets.blobs)

        def open_writer():
            writer_opens.append(True)
            return consent.store

        route = f'/improvement-experiments/{consent.saved["experiment_id"]}'
        brain = {'brain': consent.owner.brain_id}
        revoke_body = {
            'authorization_id': consent.saved['authorization_id'],
            'expected_generation': 1,
            'event_key': 'actual-main-compose-revoke',
        }
        main = self.main
        with (
            mock.patch.object(main.cfgmod, 'gate_active', return_value=False),
            mock.patch.object(main, '_read_improvement_existing', side_effect=read_existing),
            mock.patch.object(main, '_resonance_store', side_effect=open_writer),
            _forbid(main, '_improvement_experiment_service', 'Cold cannot construct service'),
            _forbid(main, '_improvement_trial_service', 'Cold cannot construct trial service'),
            mock.patch.object(main, 'RevisionBlobs', return_value=consent.assets.blobs),
            _forbid(consent.assets.blobs, 'read', 'Revoke cannot decrypt'),
        ):
            local = testclient.TestClient(main.app, base_url='http://127.0.0.1')
            self.addCleanup(local.close)
            listed = local.get(f'{route}/compose-outcomes', params=brain)
            self.assertEqual(listed.status_code, 200, listed.text)
            self.assertEqual(listed.json()['outcomes'], [])
            self.assertEqual(writer_opens, [])

            foreign = local.post(
                '/improvement-experiments/foreign-experiment/compose-revoke',
                params=brain,
                json=revoke_body,
            )
            self.assertEqual(foreign.status_code, 403, foreign.text)
            self.assertEqual(writer_opens, [])

            revoked = local.post(f'{route}/compose-revoke', params=brain, json=revoke_body)
            self.assertEqual(revoked.status_code, 200, revoked.text)
            self.assertEqual(revoked.json()['result']['status'], 'revoked')
        # The cold read came first; the writer was opened just once, for the real revoke.
        self.assertTrue(cold_reads)
        self.assertEqual(len(writer_opens), 1)
        self.assert_services_unbuilt()

    def test_shutdown_drains_experiment_before_shared_attempt_run_service_and_fences_factories(
        self,
    ):
        experiments = self.main._improvement_experiment_service()
        trial_factory = self.main._improvement_trial_service
        # Everything sits behind a single trial service and a single operation task pool.
        same_objects = (
            (experiments.trial_service, trial_factory()),
            (experiments.tasks, trial_factory().tasks),
            (experiments.execution.trial_service, experiments.trial_service),
            (experiments.execution.workspace.brain_barrier, experiments.trials.workspace),
            (experiments.proposals.tasks, experiments.operation_tasks),
            (experiments.semantic.tasks, experiments.operation_tasks),
            (experiments.composer.tasks, experiments.operation_tasks),
            (experiments.composer.execution, experiments.execution),
        )
        for actual, expected in same_objects:
            self.assertIs(actual, expected)

        order = []

        def recording(label, genuine_close):
            async def close():
                order.append(label)
                return await genuine_close()

            return close

        trials = experiments.trial_service
        with (
            mock.patch.object(
                experiments, 'close', side_effect=recording('experiments', experiments.close)
            ),
            mock.patch.object(trials, 'close', side_effect=recording('trials', trials.close)),
        ):
            asyncio.run(self.main._shutdown_improvement_trials())
        self.assertEqual(order, ['experiments', 'trials'])
        closed_parts = (
            experiments,
            experiments.proposals,
            experiments.semantic,
            experiments.composer,
            experiments.operation_tasks,
        )
        for part in closed_parts:
            self.assertTrue(part._closed)
        # Once shut down, the factory will not build a fresh service.
        with self.assertRaises(RuntimeError):
            self.main._improvement_experiment_service()


if __name__ == '__main__':
    unittest.main()
