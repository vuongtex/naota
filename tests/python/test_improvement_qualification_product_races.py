"""A late domain marker is refused, using ordinary incomplete-report fixtures.

The injected immutable marker is an unanchored negative control on purpose. It is not a
valid qualification run, nor evidence of a product, native run or quality. Cases built on
the authenticated engineering store live in the product_boundaries tests.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
from contextlib import closing
import json
import unittest
from unittest.mock import patch

import improvement_store as improvement_store_mod
from improvement_operation_execution import OperationExecution
from improvement_operation_runner import OperationRunner
from improvement_operation_tasks import OperationTasks
from improvement_role_workflow import RoleWorkflow
from improvement_trial_service import OwnerTrialService
import test_improvement_comparison_reports as reports_fixture


class QualificationProductRaceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = reports_fixture.ComparisonReportTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.assets, self.store, self.owner = (
            self.fixture.assets,
            self.fixture.store,
            self.fixture.owner,
        )

    def mark_domain(self):
        # No valid run, auth or result is made up. A marker with no anchor has to
        # be refused outright for ordinary use rather than quietly downgraded.
        with self.store._Tx(self.store) as conn:
            self.mark_in(conn)

    def mark_in(self, connection):
        self.assets._event(
            connection,
            self.owner,
            'native-qualification:' + 'a' * 64,
            'native_qualification_session',
            {'run_hash': 'a' * 64},
            {'unanchored_control_fixture': True},
        )

    def count(self, table):
        with closing(self.store._conn()) as conn:
            return conn.execute('SELECT count(*) FROM ' + table).fetchone()[0]

    def test_domain_change_during_report_blob_write_stops_last_publication(self):
        pristine = self.assets.blobs.write
        altered = []

        def do_write(brain, raw):
            checksum = pristine(brain, raw)
            item_value = json.loads(raw)
            if (
                isinstance(item_value, dict)
                and 'result_refs' in item_value
                and 'summary' in item_value
            ):
                self.mark_domain()
                altered.append(True)
            return checksum

        with patch.object(self.assets.blobs, 'write', side_effect=do_write):
            with self.assertRaisesRegex(PermissionError, 'qualification_store_anchor_required'):
                self.fixture.create()
        self.assertEqual(altered, [True])
        self.assertEqual(self.count('improvement_comparison_reports'), 0)

    def test_domain_change_after_fresh_report_proof_stops_return(self):
        persisted = self.fixture.create()
        summaries = self.fixture.reports()
        pristine = summaries._evidence

        def proof_data(*positional, **named):
            outcome = pristine(*positional, **named)
            self.mark_domain()
            return outcome

        with patch.object(summaries, '_evidence', side_effect=proof_data):
            with self.assertRaisesRegex(PermissionError, 'qualification_store_anchor_required'):
                summaries.read(self.owner, persisted['report_id'])
        self.assertEqual(
            self.count('improvement_comparison_reports'), 1, 'original encrypted history remains'
        )

    def test_domain_change_before_selection_transaction_stops_keep_base_publication(self):
        plans = self.fixture.h.h.plans()
        original_tx = self.store._Tx
        altered = []

        def transaction(store):
            with original_tx(store) as conn:
                self.mark_in(conn)
            altered.append(True)
            return original_tx(store)

        with patch.object(self.store, '_Tx', side_effect=transaction):
            with self.assertRaisesRegex(PermissionError, 'qualification_store_anchor_required'):
                plans.select(
                    self.owner,
                    'association-experiment',
                    'keep_base',
                    ordinal=None,
                    expected_generation=self.fixture.h.frozen['generation'],
                    event_key='late-domain-selection',
                )
        self.assertEqual(altered, [True])
        self.assertEqual(self.count('improvement_experiment_selections'), 0)

    def test_domain_change_while_owned_role_resolves_stops_result_return(self):
        async def exercise():
            plans = self.fixture.h.h.plans()
            execution = OperationExecution(plans, OwnerTrialService(plans.host))
            pipeline = RoleWorkflow(
                execution, OperationTasks(execution, OperationRunner(execution))
            )

            async def controlled_result():
                self.mark_domain()
                return {'control_fixture': 'not a product or model result'}

            try:
                with self.assertRaisesRegex(PermissionError, 'qualification_store_anchor_required'):
                    await pipeline._run_owned(
                        self.owner,
                        'association-experiment',
                        'late-domain-role-result',
                        {'control_fixture': True},
                        controlled_result,
                    )
            finally:
                await pipeline.close()

        asyncio.run(exercise())


if __name__ == '__main__':
    unittest.main()
