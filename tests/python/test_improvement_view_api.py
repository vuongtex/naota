"""Owner view controls reveal metadata only; current evidence is never treated as a grant."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import json
import threading
import unittest
from unittest.mock import patch

import test_improvement_view_sources as sources
import test_improvement_workflow_api as api_fixtures
from improvement_claude import ClaudeTrialAdapter


class ViewApiTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    mount = api_fixtures.WorkflowApiTests.mount
    owner_session = api_fixtures.WorkflowApiTests.owner_session
    service_factory = api_fixtures.WorkflowApiTests.service_factory
    read_store = api_fixtures.WorkflowApiTests.read_store
    request = api_fixtures.WorkflowApiTests.request
    post = api_fixtures.WorkflowApiTests.post

    def resolve_brain(self, brain):
        self.factory_calls.append(('brain', threading.get_ident()))
        return self.owner.brain_id if brain == 'brain' else self.owner.brain_id + '-ungranted'

    async def asyncSetUp(self):
        await sources.SourceFixture.asyncSetUp(self)
        self.mount()

    def payload(self, key, generation=None):
        return {
            'comparison_id': self.comparison['id'],
            'expected_generation': self.generation() if generation is None else generation,
            'event_key': key,
        }

    async def test_view_routes_deny_token_before_brain_body_or_service_factory(self):
        locations = [
            ('POST', '/improvement-experiments/invalid/' + action)
            for action in ('view-freeze', 'view-evidence')
        ]
        locations.append(('GET', '/improvement-experiments/invalid/views/invalid'))
        for method, location in locations:
            self.factory_calls.clear()
            outcome = await self.client.request(
                method,
                location + '?brain=foreign',
                content=b'invalid',
                headers={'authorization': 'Bearer synthetic-full-token'},
            )
            self.assertEqual(outcome.status_code, 403, (location, outcome.text))
            self.assertEqual(self.factory_calls, [])

    async def test_closed_view_controls_reject_caller_proofs_before_service(self):
        for action in ('view-freeze', 'view-evidence'):
            self.factory_calls.clear()
            outcome = await self.post(
                action,
                **(
                    self.payload('deny-view-caller-proof')
                    | {
                        'allow_unknown': True,
                        'native_ready': True,
                        'variant': 'candidate',
                        'view_hash': 'a' * 64,
                    }
                ),
            )
            self.assertEqual(outcome.status_code, 400, outcome.text)
            self.assertNotIn('service', [name for name, _ in self.factory_calls])

    async def test_actual_publication_current_projection_and_cold_history_after_revoke_and_off(
        self,
    ):
        initial, tallies, epoch = (
            self.f.f.f.skill.read_bytes(),
            self.counts(),
            self.generation(),
        )
        payload = self.payload('http-publish-exact-views', epoch)
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            side_effect=AssertionError('View controls cannot probe/query native'),
        ):
            locked = await self.post('view-freeze', **payload)
            self.assertEqual(locked.status_code, 200, locked.text)
            stored = locked.json()['result']
            self.assertEqual(stored['generation'], epoch + 1)
            self.assertEqual(self.counts(), (2, 2, 1, tallies[-1]))
            evidence_payload = self.payload('http-check-current-views')
            active = await self.post('view-evidence', **evidence_payload)
            self.assertEqual(active.status_code, 200, active.text)
        meta_info = self.service.views.read_existing(self.owner, self.comparison['id'])
        projection = active.json()['result']
        self.assertEqual(projection['view_binding'], meta_info)
        self.assertEqual(projection['evidence_scope'], 'current_view_sources_and_semantics')
        self.assertEqual(
            set(projection['observational_unknowns']), {'actual_reasoning', 'actual_input_use'}
        )
        for hidden in (
            'cli_path',
            'private-owner-answer',
            'protected_content',
            '"content"',
            'native_ready',
        ):
            self.assertNotIn(hidden, json.dumps(projection))
        self.assertEqual(self.f.f.f.skill.read_bytes(), initial)
        self.host.revoke(
            self.owner,
            self.comparison['experiment_id'],
            expected_generation=1,
            event_key='http-revoke-view-grant',
        )
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='http-view-policy-off'
        )
        with patch.object(
            self.assets.blobs,
            'read',
            side_effect=AssertionError('Historical freeze replay cannot decrypt'),
        ):
            rerun = await self.post('view-freeze', **payload)
            self.assertEqual(rerun.json(), locked.json())
        refused = await self.post('view-evidence', **evidence_payload)
        self.assertEqual(refused.status_code, 403, refused.text)
        with patch.object(
            self.assets.blobs, 'read', side_effect=AssertionError('Cold metadata cannot decrypt')
        ):
            self.factory_calls.clear()
            trail = await self.request(
                'GET',
                '/improvement-experiments/'
                + self.comparison['experiment_id']
                + '/views/'
                + self.comparison['id'],
            )
            self.assertEqual(trail.status_code, 200, trail.text)
            self.assertEqual(trail.json()['view_binding'], meta_info)
            self.assertNotIn('service', [name for name, _ in self.factory_calls])

    async def test_foreign_url_or_brain_cannot_freeze_a_valid_comparison(self):
        tallies = self.counts()
        with patch.object(
            self.assets.blobs, 'read', side_effect=AssertionError('Foreign scope cannot decrypt')
        ):
            for location in (
                '/improvement-experiments/missing-experiment/view-freeze',
                '/improvement-experiments/'
                + self.comparison['experiment_id']
                + '/view-freeze?brain=other',
            ):
                outcome = await self.request(
                    'POST', location, json=self.payload('deny-foreign-view-scope')
                )
                self.assertEqual(outcome.status_code, 403, (location, outcome.text))
        self.assertEqual(self.counts(), tallies)

    async def test_cancelled_http_publication_stays_owned_and_stop_waits_for_source_thread(self):
        joined, release, stabilized = threading.Event(), threading.Event(), threading.Event()
        lock, finish = self.service.views.freeze_comparison, self.service._finish_stop
        epoch = self.generation()

        def blocked(*args, **kwargs):
            joined.set()
            try:
                if not release.wait(15):
                    raise AssertionError('Test source thread was not released')
                return lock(*args, **kwargs)
            finally:
                stabilized.set()

        def finish_after_origin(*pos_args, **kw_args):
            self.assertTrue(
                stabilized.is_set(),
                'Stop must join its owned view source thread before final settlement',
            )
            return finish(*pos_args, **kw_args)

        with (
            patch.object(self.service.views, 'freeze_comparison', side_effect=blocked),
            patch.object(self.service, '_finish_stop', side_effect=finish_after_origin),
        ):
            req = asyncio.create_task(
                self.post('view-freeze', **self.payload('http-owned-blocked-view-freeze', epoch))
            )
            stopper = None
            try:
                self.assertTrue(await asyncio.to_thread(joined.wait, 5))
                req.cancel()
                stopper = asyncio.create_task(
                    self.service.cancel(
                        self.owner,
                        self.comparison['experiment_id'],
                        expected_generation=epoch,
                        event_key='stop-during-owned-view-freeze',
                    )
                )
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(asyncio.shield(stopper), 5)
            finally:
                release.set()
            with self.assertRaises(asyncio.CancelledError):
                await req
            halted = await stopper
            self.assertEqual(halted['current']['phase'], 'cancelled')
        self.assertTrue(stabilized.is_set())
        self.assertEqual(self.counts()[:3], (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
