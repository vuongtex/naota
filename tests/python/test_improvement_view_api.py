"""HTTP controls for freezing and checking an experiment's views.

They only ever reveal metadata. Fresh evidence about the current sources is reported, never
treated as permission, and every refusal happens before the service factory is touched.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio, json, threading, unittest
from unittest.mock import patch

# Dữ liệu mẫu mượn từ các file test khác, nạp TRƯỚC mã server vì nó trỏ thư mục trạng thái sang chỗ tạm
import test_improvement_view_sources as sources
import test_improvement_workflow_api as api_fixtures

# Mã server được kiểm
from improvement_claude import ClaudeTrialAdapter

VIEW_ACTIONS = ('view-freeze', 'view-evidence')
# Fields a caller might send to vouch for itself; the controls must reject all of them.
CALLER_PROOFS = {
    'allow_unknown': True,
    'native_ready': True,
    'variant': 'candidate',
    'view_hash': 'a' * 64,
}
HIDDEN_FROM_PROJECTION = (
    'cli_path',
    'private-owner-answer',
    'protected_content',
    '"content"',
    'native_ready',
)


def no_decrypt(assets, message):
    """Patch the blob reader so any attempt to decrypt fails the test with ``message``."""
    return patch.object(assets.blobs, 'read', side_effect=AssertionError(message))


class ViewApiTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    # The HTTP harness comes from the workflow API tests. Its `mount` calls our
    # `resolve_brain` and records every factory it touches in `factory_calls`. The class is
    # only referenced here, never bound at module level, so unittest does not run it twice.
    _harness = api_fixtures.WorkflowApiTests
    mount = _harness.mount
    owner_session = _harness.owner_session
    service_factory = _harness.service_factory
    read_store = _harness.read_store
    request = _harness.request
    post = _harness.post

    def resolve_brain(self, brain):
        self.factory_calls.append(('brain', threading.get_ident()))
        granted = self.owner.brain_id
        return granted if brain == 'brain' else granted + '-ungranted'

    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.mount()

    def view_body(self, event_key, generation=None):
        expected = generation if generation is not None else self.generation()
        return {
            'comparison_id': self.comparison['id'],
            'expected_generation': expected,
            'event_key': event_key,
        }

    def restart_factory_log(self):
        """Forget earlier factory calls so the next request is judged on its own."""
        self.factory_calls.clear()

    def factory_names(self):
        return [name for name, _thread in self.factory_calls]

    def experiment_url(self, suffix):
        return f"/improvement-experiments/{self.comparison['experiment_id']}{suffix}"

    def assert_status(self, response, expected, context=None):
        self.assertEqual(response.status_code, expected, context or response.text)

    async def test_view_routes_deny_token_before_brain_body_or_service_factory(self):
        probes = [('POST', f'/improvement-experiments/invalid/{name}') for name in VIEW_ACTIONS]
        probes += [('GET', '/improvement-experiments/invalid/views/invalid')]
        token = {'authorization': 'Bearer synthetic-full-token'}
        for method, url in probes:
            self.restart_factory_log()
            answer = await self.client.request(
                method, f'{url}?brain=foreign', content=b'invalid', headers=token
            )
            self.assert_status(answer, 403, (url, answer.text))
            self.assertEqual(self.factory_calls, [])

    async def test_closed_view_controls_reject_caller_proofs_before_service(self):
        for action in VIEW_ACTIONS:
            self.restart_factory_log()
            vouched = {**self.view_body('deny-view-caller-proof'), **CALLER_PROOFS}
            self.assert_status(await self.post(action, **vouched), 400)
            self.assertNotIn('service', self.factory_names())

    async def test_actual_publication_current_projection_and_cold_history_after_revoke_and_off(
        self,
    ):
        skill_file = self.f.f.f.skill
        original_skill = skill_file.read_bytes()
        rows_at_start = self.counts()
        start_generation = self.generation()
        freeze_body = self.view_body('http-publish-exact-views', start_generation)

        native_probe = AssertionError('View controls cannot probe/query native')
        with patch.object(ClaudeTrialAdapter, 'verify', side_effect=native_probe):
            frozen = await self.post('view-freeze', **freeze_body)
            self.assert_status(frozen, 200)
            self.assertEqual(frozen.json()['result']['generation'], start_generation + 1)
            self.assertEqual(self.counts(), (2, 2, 1, rows_at_start[-1]))
            evidence_body = self.view_body('http-check-current-views')
            evidence = await self.post('view-evidence', **evidence_body)
            self.assert_status(evidence, 200)

        stored_binding = self.service.views.read_existing(self.owner, self.comparison['id'])
        result = evidence.json()['result']
        self.assertEqual(result['view_binding'], stored_binding)
        self.assertEqual(result['evidence_scope'], 'current_view_sources_and_semantics')
        unknowns = set(result['observational_unknowns'])
        self.assertEqual(unknowns, {'actual_reasoning', 'actual_input_use'})
        result_text = json.dumps(result)
        for secret in HIDDEN_FROM_PROJECTION:
            self.assertNotIn(secret, result_text)
        self.assertEqual(skill_file.read_bytes(), original_skill)

        # Pull the grant back and turn the policy off. From here only history is readable.
        experiment_id = self.comparison['experiment_id']
        self.host.revoke(
            self.owner, experiment_id, expected_generation=1, event_key='http-revoke-view-grant'
        )
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='http-view-policy-off'
        )
        with no_decrypt(self.assets, 'Historical freeze replay cannot decrypt'):
            replay = await self.post('view-freeze', **freeze_body)
            self.assertEqual(replay.json(), frozen.json())
        self.assert_status(await self.post('view-evidence', **evidence_body), 403)
        with no_decrypt(self.assets, 'Cold metadata cannot decrypt'):
            self.restart_factory_log()
            views_url = self.experiment_url(f"/views/{self.comparison['id']}")
            cold = await self.request('GET', views_url)
            self.assert_status(cold, 200)
            self.assertEqual(cold.json()['view_binding'], stored_binding)
            self.assertNotIn('service', self.factory_names())

    async def test_foreign_url_or_brain_cannot_freeze_a_valid_comparison(self):
        rows_at_start = self.counts()
        outside_urls = (
            '/improvement-experiments/missing-experiment/view-freeze',
            self.experiment_url('/view-freeze?brain=other'),
        )
        with no_decrypt(self.assets, 'Foreign scope cannot decrypt'):
            for url in outside_urls:
                body = self.view_body('deny-foreign-view-scope')
                answer = await self.request('POST', url, json=body)
                self.assert_status(answer, 403, (url, answer.text))
        self.assertEqual(self.counts(), rows_at_start)

    async def test_cancelled_http_publication_stays_owned_and_stop_waits_for_source_thread(self):
        inside_freeze = threading.Event()
        let_go = threading.Event()
        source_thread_over = threading.Event()
        views = self.service.views
        original_freeze = views.freeze_comparison
        original_finish_stop = self.service._finish_stop
        start_generation = self.generation()

        def blocking_freeze(*args, **kwargs):
            inside_freeze.set()
            try:
                if not let_go.wait(15):
                    raise AssertionError('Test source thread was not released')
                return original_freeze(*args, **kwargs)
            finally:
                source_thread_over.set()

        def finish_stop_checked(*args, **kwargs):
            self.assertTrue(
                source_thread_over.is_set(),
                'Stop must join its owned view source thread before final settlement',
            )
            return original_finish_stop(*args, **kwargs)

        stop_request = {
            'expected_generation': start_generation,
            'event_key': 'stop-during-owned-view-freeze',
        }
        with (
            patch.object(views, 'freeze_comparison', side_effect=blocking_freeze),
            patch.object(self.service, '_finish_stop', side_effect=finish_stop_checked),
        ):
            body = self.view_body('http-owned-blocked-view-freeze', start_generation)
            http_call = asyncio.create_task(self.post('view-freeze', **body))
            stop_call = None
            try:
                self.assertTrue(await asyncio.to_thread(inside_freeze.wait, 5))
                http_call.cancel()
                experiment_id = self.comparison['experiment_id']
                stop_call = asyncio.create_task(
                    self.service.cancel(self.owner, experiment_id, **stop_request)
                )
                # The source thread is still blocked, so the stop has to keep waiting on it.
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.shield(stop_call), 5)
            finally:
                let_go.set()
            with self.assertRaises(asyncio.CancelledError):
                await http_call
            settled = await stop_call
            self.assertEqual(settled['current']['phase'], 'cancelled')
        self.assertTrue(source_thread_over.is_set())
        self.assertEqual(self.counts()[:3], (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
