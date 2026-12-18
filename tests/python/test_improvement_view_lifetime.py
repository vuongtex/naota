"""Rebuilding a retained host may replace only lifetimes that are fully closed and concrete."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import unittest
from unittest.mock import patch

import improvement_store as IM
from improvement_claude import ClaudeTrialAdapter
from improvement_experiment_service import ExperimentService
from improvement_trial_service import OwnerTrialService
from improvement_views import EffectiveViews
import test_improvement_view_next as next_fixtures
import test_improvement_view_sources as sources


class ViewLifespanTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    owned_service = next_fixtures.ViewNextTests.owned_service
    admit = next_fixtures.ViewNextTests.admit

    def rebuild(self):
        owner_svc = OwnerTrialService(self.host)
        self.addAsyncCleanup(owner_svc.close)
        svc = ExperimentService(self.f.plans, owner_svc)
        self.addAsyncCleanup(svc.close)
        return svc

    async def test_rebuilt_owner_can_use_frozen_views_after_both_prior_lifetimes_close(self):
        prev, meta_info = self.owned_service()
        earlier = prev.views
        await prev.close()
        await prev.trial_service.close()
        reassembled = self.rebuild()
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            accepted = self.admit(reassembled, key='view-lifetime-rebuilt-current-admission')
        self.assertEqual(accepted.request['view']['binding_hash'], meta_info['binding_hash'])
        self.assertIsNot(reassembled.views, earlier)
        self.assertIs(reassembled.views.semantic, reassembled.semantic)
        self.assertIs(reassembled.trials._views, reassembled.views)
        self.assertIs(self.host._views, reassembled.views)

    async def test_closed_role_with_live_owner_cannot_replace_its_bound_resolver(self):
        prev, meta_info = self.owned_service()
        await prev.close()
        self.assertFalse(prev.trial_service._closed)
        tallies = self.counts()
        with (
            patch.object(
                self.assets.blobs,
                'read',
                side_effect=AssertionError('Busy construction cannot decrypt'),
            ),
            patch.object(
                ClaudeTrialAdapter,
                'verify',
                side_effect=AssertionError('Busy construction cannot probe'),
            ),
            self.assertRaisesRegex(IM.ConflictError, 'view_lifetime_unavailable'),
        ):
            self.rebuild()
        self.assertEqual(self.counts(), tallies)
        self.assertIs(self.host._views, prev.views)
        self.assertIs(self.f.plans.admission.trials._views, prev.views)
        pristine = EffectiveViews(self.f.plans, prev.semantic)
        with self.assertRaisesRegex(IM.ConflictError, 'already_bound'):
            self.host.bind_views(pristine)
        with self.assertRaisesRegex(IM.ConflictError, 'already_bound'):
            self.f.plans.admission.trials.bind_views(pristine)
        await prev.trial_service.close()
        reassembled = self.rebuild()
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            accepted = self.admit(reassembled, key='view-lifetime-admit-after-explicit-refusal')
        self.assertEqual(accepted.request['view']['binding_hash'], meta_info['binding_hash'])
        self.assertIs(reassembled.views.semantic, reassembled.semantic)

    async def test_missing_pending_cancelled_or_failed_owner_close_never_allows_rebinding(self):
        prev, _ = self.owned_service()
        await prev.close()
        await prev.trial_service.close()
        owner, complete = prev.trial_service, prev.trial_service._closing
        queued = asyncio.get_running_loop().create_future()
        aborted = asyncio.get_running_loop().create_future()
        aborted.cancel()
        errored = asyncio.get_running_loop().create_future()
        errored.set_exception(
            RuntimeError('Synthetic incomplete cleanup; never a successful close')
        )
        try:
            for closing in (None, queued, aborted, errored):
                with self.subTest(closing=closing):
                    owner._closing = closing
                    with self.assertRaisesRegex(IM.ConflictError, 'view_lifetime_unavailable'):
                        self.rebuild()
                    self.assertIs(self.host._views, prev.views)
                    self.assertIs(self.f.plans.admission.trials._views, prev.views)
                    pristine = EffectiveViews(self.f.plans, prev.semantic)
                    with self.assertRaisesRegex(IM.ConflictError, 'already_bound'):
                        self.host.bind_views(pristine)
                    with self.assertRaisesRegex(IM.ConflictError, 'already_bound'):
                        self.f.plans.admission.trials.bind_views(pristine)
        finally:
            owner._closing = complete
            queued.cancel()
            errored.exception()

    async def test_live_semantic_remains_usable_when_only_original_owner_is_closed(self):
        prev, meta_info = self.owned_service()
        await prev.trial_service.close()
        self.assertFalse(prev.semantic._closed)
        reassembled = self.rebuild()
        self.assertIs(reassembled.views, prev.views)
        with patch.object(
            ClaudeTrialAdapter,
            'verify',
            return_value={'supported': True, 'capability_hash': 'c' * 64},
        ):
            accepted = self.admit(reassembled, key='view-lifetime-live-semantic-new-owner')
        self.assertEqual(accepted.request['view']['binding_hash'], meta_info['binding_hash'])


if __name__ == '__main__':
    unittest.main()
