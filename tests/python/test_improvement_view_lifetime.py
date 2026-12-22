"""Rebuilding the experiment service on a retained host.

A rebuilt service may swap in a fresh view resolver only when every earlier lifetime that bound
the old one is fully and successfully closed. Anything less keeps the old resolver bound.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio, unittest
from unittest.mock import patch

# Mã server được kiểm
from improvement_claude import ClaudeTrialAdapter
from improvement_experiment_service import ExperimentService
import improvement_store as IM
from improvement_trial_service import OwnerTrialService
from improvement_views import EffectiveViews

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_view_next as next_fixtures
import test_improvement_view_sources as sources

SUPPORTED_PROBE = {'supported': True, 'capability_hash': 'c' * 64}
STILL_BOUND = 'already_bound'
LIFETIME_BUSY = 'view_lifetime_unavailable'


def native_probe_says_supported():
    return patch.object(ClaudeTrialAdapter, 'verify', return_value=SUPPORTED_PROBE)


def forbidden(target, attribute, message):
    """Patch ``attribute`` so touching it fails the test with ``message``."""
    return patch.object(target, attribute, side_effect=AssertionError(message))


class ViewLifespanTests(sources.SourceFixture, unittest.IsolatedAsyncioTestCase):
    _donor = next_fixtures.ViewNextTests
    owned_service = _donor.owned_service
    admit = _donor.admit

    def _rebuild_service(self):
        """A brand new owner trial service plus experiment service on the same host."""
        owner = OwnerTrialService(self.host)
        self.addAsyncCleanup(owner.close)
        rebuilt_service = ExperimentService(self.f.plans, owner)
        self.addAsyncCleanup(rebuilt_service.close)
        return rebuilt_service

    async def _fully_closed_previous(self):
        old_service, view_metadata = self.owned_service()
        await old_service.close()
        await old_service.trial_service.close()
        return old_service, view_metadata

    def _admit_with_probe(self, experiments, event_key):
        with native_probe_says_supported():
            return self.admit(experiments, key=event_key)

    def assert_admitted_on_frozen_view(self, service, event_key, view_metadata):
        admission = self._admit_with_probe(service, event_key)
        self.assertEqual(admission.request['view']['binding_hash'], view_metadata['binding_hash'])

    def _assert_old_resolver_still_bound(self, previous):
        admission_trials = self.f.plans.admission.trials
        self.assertIs(self.host._views, previous.views)
        self.assertIs(admission_trials._views, previous.views)
        replacement = EffectiveViews(self.f.plans, previous.semantic)
        with self.assertRaisesRegex(IM.ConflictError, STILL_BOUND):
            self.host.bind_views(replacement)
        with self.assertRaisesRegex(IM.ConflictError, STILL_BOUND):
            admission_trials.bind_views(replacement)

    async def test_rebuilt_owner_can_use_frozen_views_after_both_prior_lifetimes_close(self):
        old_service, view_metadata = await self._fully_closed_previous()
        fresh = self._rebuild_service()
        self.assert_admitted_on_frozen_view(
            fresh, 'view-lifetime-rebuilt-current-admission', view_metadata
        )
        self.assertIsNot(fresh.views, old_service.views)
        self.assertIs(fresh.views.semantic, fresh.semantic)
        self.assertIs(fresh.trials._views, fresh.views)
        self.assertIs(self.host._views, fresh.views)

    async def test_closed_role_with_live_owner_cannot_replace_its_bound_resolver(self):
        old_service, view_metadata = self.owned_service()
        await old_service.close()
        self.assertFalse(old_service.trial_service._closed)
        rows_at_start = self.counts()
        with (
            forbidden(self.assets.blobs, 'read', 'Busy construction cannot decrypt'),
            forbidden(ClaudeTrialAdapter, 'verify', 'Busy construction cannot probe'),
            self.assertRaisesRegex(IM.ConflictError, LIFETIME_BUSY),
        ):
            self._rebuild_service()
        # Being refused must not have written anything.
        self.assertEqual(self.counts(), rows_at_start)
        self._assert_old_resolver_still_bound(old_service)

        # When the owner service closes as well, rebuilding is allowed.
        await old_service.trial_service.close()
        fresh = self._rebuild_service()
        self.assert_admitted_on_frozen_view(
            fresh, 'view-lifetime-admit-after-explicit-refusal', view_metadata
        )
        self.assertIs(fresh.views.semantic, fresh.semantic)

    async def test_missing_pending_cancelled_or_failed_owner_close_never_allows_rebinding(self):
        old_service, _view_metadata = await self._fully_closed_previous()
        owner = old_service.trial_service
        real_closing = owner._closing
        loop = asyncio.get_running_loop()
        never_done, was_cancelled, blew_up = (loop.create_future() for _ in range(3))
        was_cancelled.cancel()
        blew_up.set_exception(
            RuntimeError('Synthetic incomplete cleanup; never a successful close')
        )
        try:
            # Walk the owner close through every state that is unfinished or unsuccessful.
            for state in (None, never_done, was_cancelled, blew_up):
                with self.subTest(closing=state):
                    owner._closing = state
                    with self.assertRaisesRegex(IM.ConflictError, LIFETIME_BUSY):
                        self._rebuild_service()
                    self._assert_old_resolver_still_bound(old_service)
        finally:
            owner._closing = real_closing
            never_done.cancel()
            blew_up.exception()

    async def test_live_semantic_remains_usable_when_only_original_owner_is_closed(self):
        old_service, view_metadata = self.owned_service()
        await old_service.trial_service.close()
        self.assertFalse(old_service.semantic._closed)
        fresh = self._rebuild_service()
        # The semantic service never closed, so its resolver is carried over as is.
        self.assertIs(fresh.views, old_service.views)
        self.assert_admitted_on_frozen_view(
            fresh, 'view-lifetime-live-semantic-new-owner', view_metadata
        )


if __name__ == '__main__':
    unittest.main()
