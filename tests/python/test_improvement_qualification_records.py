"""Durable qualification records, checked against the real trial and agent-call ledgers.

The trial fixture is rebuilt inside a qualification Session. That makes the M0 anchor, the
encrypted attempt links and the agent_calls rows all real rather than mocked. No native engine
or provider process is ever launched.
"""

from _paths import ROOT, SERVER  # noqa: F401

import importlib
import importlib.util
import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

import improvement_store
import test_improvement_qualification_session as session_cases
import test_improvement_trials as trial_cases
from improvement_blobs import AssetUnavailable
from improvement_trial_products import TrialProducts
from improvement_trial_results import TrialResults
from resonance_store import Principal

CAPABILITY = 'c' * 64
WRONG_CAPABILITY = 'd' * 64
NOT_PRODUCT = 'non_product_execution_domain'
INPUT_VERSION = 'improvement_native_formats.input_version'
ATTEMPT_LINK_SQL = (
    "SELECT result_json FROM improvement_events WHERE operation='native_qualification_attempt'"
)


def session_time_module():
    """The `time` module improvement_qualification_session reads its clock from."""
    return importlib.import_module('improvement_qualification_session').time


class QualificationRecordsTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.find_spec('improvement_qualification_records')
        self.assertIsNotNone(spec, 'durable domain owner missing')
        self.records = importlib.import_module(spec.name)
        session_suite = session_cases.QualificationSessionTests()
        session_suite.setUp()
        self.addCleanup(session_suite.doCleanups)
        session = session_suite.open(maximum_queries=1)
        self.session = session

        def build_cases_in_session(fixture):
            # Everything the case fixture would create for itself comes from the Session.
            provided = {
                'root': session.root,
                'rs': session.assets.store,
                'assets': session.assets,
                'cases': trial_cases.fixtures.IC.CaseStore(session.assets),
                'owner': session.principal,
                'other': Principal('owner', 'owner', 'foreign-brain'),
            }
            for attribute, value in provided.items():
                setattr(fixture, attribute, value)

        case_suite = trial_cases.fixtures.ImprovementCaseTests
        with patch.object(case_suite, 'setUp', build_cases_in_session):
            self.fixture = trial_cases.TrialStoreTests()
            self.fixture.setUp()
        trial_request = self.fixture.request
        trial_request['engine_config'] = dict(session._pin)
        trial_request['pins']['engine_config_hash'] = improvement_store._hash(session._pin)
        # Input format 1 is pinned deliberately. This suite is about the durable records; it
        # does not qualify baseline5 or any native pipeline.
        self.enterContext(patch(INPUT_VERSION, return_value=1))
        self.row, self.token = self.fixture.prepared()
        self.identifier = self.row['trial_id']
        self.owner = session.principal
        self.trials = self.fixture.trials

    @property
    def store(self):
        return self.session.assets.store

    @property
    def call_id(self):
        return self.row['attempts'][0]['call_id']

    def write_sql(self, sql, *params):
        with self.store._Tx(self.store) as tx:
            tx.execute(sql, params)

    def bind(self, row=None, token=None, **overrides):
        trial = row or self.row
        overrides.setdefault('capability_hash', CAPABILITY)
        return self.session.bind_attempt(
            self.trials,
            self.owner,
            trial['trial_id'],
            expected_generation=trial['generation'],
            lease_token=token or self.token,
            **overrides,
        )

    def read(self, assets=None, **overrides):
        lookup = {'kind': 'trial', 'subject_id': self.identifier, 'attempt': 1}
        lookup['capability_hash'] = CAPABILITY
        lookup.update(overrides)
        return self.records.read_attempt(assets or self.session.assets, self.owner, **lookup)

    def attempt_links(self):
        with closing(self.store._conn()) as db:
            return [json.loads(row[0]) for row in db.execute(ATTEMPT_LINK_SQL)]

    def link_blob_path(self, link):
        return self.session.assets.blobs._path(self.owner.brain_id, link['blob_hash'])

    def prepare_second_repeat(self):
        """A second repeat of the same trial, reserved, claimed and prepared."""
        reservation = self.fixture.reserve('qualification-second-trial', repeat=2)
        second_id = reservation['trial_id']
        lease = self.trials.claim(
            self.owner, second_id, expected_generation=reservation['generation']
        )
        held = {'expected_generation': lease['generation'], 'lease_token': lease['lease_token']}
        manifest = self.trials.materialize(
            self.owner, second_id, baseline_context=self.fixture.context, **held
        )
        prepared_receipt = self.trials.workspace.prepare(second_id, 1, manifest)
        prepared_row = self.trials.prepared(self.owner, second_id, receipt=prepared_receipt, **held)
        return prepared_row, lease['lease_token']

    def test_store_carries_readonly_expected_run_anchor_and_missing_root_cannot_downgrade(self):
        session_assets = self.session.assets
        self.assertEqual(session_assets.qualification_anchor, self.session.run_hash)
        with self.assertRaises(AttributeError):
            session_assets.qualification_anchor = None
        # Remove the session root event (after lifting the delete guard): reads must not fall
        # back to treating the store as an ordinary one.
        with self.store._Tx(self.store) as tx:
            tx.execute('DROP TRIGGER improvement_events_delete')
            tx.execute(
                "DELETE FROM improvement_events WHERE operation='native_qualification_session'"
            )
        with self.assertRaises(AssetUnavailable):
            self.records.read_run(session_assets, self.owner)

    def test_real_prepared_attempt_call_binding_is_encrypted_idempotent_and_cold_readable(self):
        binding, again = self.bind(), self.bind()
        self.assertEqual(binding, again)
        self.assertEqual(binding['run_hash'], self.session.run_hash)
        self.assertEqual(binding['call_id'], self.call_id)
        self.assertEqual(binding['capability_hash'], CAPABILITY)
        self.assertEqual(self.read(), binding)
        stored_links = self.attempt_links()
        self.assertEqual(len(stored_links), 1)
        on_disk = self.link_blob_path(stored_links[0]).read_text()
        self.assertTrue(on_disk.startswith('enc:'))
        self.assertNotIn(self.identifier, on_disk)

        self.session.close()
        root, run_hash = self.session.root, self.session.run_hash
        archive, archive_owner = self.session.open_forensic(root, expected_run_hash=run_hash)
        self.assertEqual(archive_owner, self.owner)
        self.assertEqual(self.read(archive), binding)
        # The forensic copy refuses writes and opens only for the matching run hash.
        with closing(archive.store._conn()) as db:
            with self.assertRaises(sqlite3.OperationalError):
                db.execute('DELETE FROM agent_calls')
        with self.assertRaises(AssetUnavailable):
            self.session.open_forensic(root, expected_run_hash='d' * 64)
        with self.assertRaises(PermissionError):
            self.bind()

    def test_two_real_attempts_compete_atomically_for_one_budget_and_replay_costs_no_more(self):
        rivals = [(self.row, self.token), self.prepare_second_repeat()]

        def bind_or_reason(rival):
            try:
                return self.bind(*rival)
            except PermissionError as refusal:
                return str(refusal)

        with ThreadPoolExecutor(max_workers=2) as workers:
            answers = list(workers.map(bind_or_reason, rivals))
        winners = [answer for answer in answers if type(answer) is dict]
        losers = [answer for answer in answers if type(answer) is str]
        self.assertEqual(len(winners), 1, answers)
        self.assertEqual(losers, ['qualification_query_budget_exhausted'])
        # The winner binding again is a free replay with the identical answer.
        won = 0 if type(answers[0]) is dict else 1
        self.assertEqual(bind_or_reason(rivals[won]), answers[won])

    def test_missing_attempt_link_inside_anchored_store_never_becomes_product_domain(self):
        session_assets = self.session.assets
        with self.assertRaises(AssetUnavailable):
            self.read()
        with self.assertRaisesRegex(PermissionError, NOT_PRODUCT):
            self.records.require_product_store(session_assets, self.owner)
        # Missing a domain marker in a report is no reason to relax the durable fence.
        unmarked_report = {'verdict': 'pass'}
        self.assertNotIn('execution_domain', unmarked_report)

    def test_foreign_owner_pin_capability_and_ledger_binding_refuse(self):
        outsider = Principal('owner', 'owner', 'foreign')
        with self.assertRaises(PermissionError):
            self.session.bind_attempt(
                self.trials,
                outsider,
                self.identifier,
                expected_generation=self.row['generation'],
                lease_token=self.token,
                capability_hash=CAPABILITY,
            )
        # Point the ledger row at a foreign mirror: binding must refuse, then work once fixed.
        self.write_sql("UPDATE agent_calls SET mirror_ref='foreign' WHERE id=?", self.call_id)
        with self.assertRaises(improvement_store.ConflictError):
            self.bind()
        own_mirror = f'improvement_trial:{self.identifier}'
        self.write_sql('UPDATE agent_calls SET mirror_ref=? WHERE id=?', own_mirror, self.call_id)
        self.bind()
        with self.assertRaises(AssetUnavailable):
            self.read(capability_hash=WRONG_CAPABILITY)
        with self.assertRaises(improvement_store.ConflictError):
            self.bind(capability_hash=WRONG_CAPABILITY)

    def test_live_bind_checks_lease_expiry_engine_state_and_session_expiry(self):
        with self.assertRaises(improvement_store.ConflictError):
            self.bind(token='foreign-lease')
        run_deadline = self.session.scope()['deadline_at']
        with patch.object(session_time_module(), 'time', return_value=run_deadline):
            with self.assertRaisesRegex(PermissionError, 'expired'):
                self.bind()
        self.bind()
        self.trials.start_engine(
            self.owner,
            self.identifier,
            expected_generation=self.row['generation'],
            lease_token=self.token,
        )
        with self.assertRaises(improvement_store.ConflictError):
            self.bind()
        cold = self.read()
        self.assertEqual(
            cold['run_hash'], self.session.run_hash, 'cold history ignores live lease/status'
        )

    def test_cold_read_authenticates_actual_call_and_encrypted_link_after_workspace_cleanup(self):
        trial_id = self.identifier
        self.bind()
        self.trials.workspace.cleanup(trial_id, 1)
        self.assertEqual(self.read()['subject_id'], trial_id)
        self.write_sql("UPDATE agent_calls SET reason_ref='foreign-call' WHERE id=?", self.call_id)
        with self.assertRaises(improvement_store.ConflictError):
            self.read()

    def test_unanchored_reopen_or_corrupt_link_cannot_read_engineering_as_historical_product(self):
        self.bind()
        without_anchor = improvement_store.ImprovementStore(self.store, self.session.assets.blobs)
        with self.assertRaisesRegex(PermissionError, 'anchor_required'):
            self.read(without_anchor)
        self.link_blob_path(self.attempt_links()[0]).unlink()
        with self.assertRaises(AssetUnavailable):
            self.read()

    def test_actual_default_trial_product_result_read_and_publication_refuse_durable_domain_before_data(
        self,
    ):
        trial_results = TrialResults(self.trials)
        with closing(self.store._conn()) as db:
            stored_trial = self.trials._row(db, self.owner.brain_id, self.identifier)

            def cold_read():
                return trial_results.read(self.owner, self.identifier, 1)

            def publication():
                return trial_results.finish(
                    self.owner,
                    self.identifier,
                    expected_generation=self.row['generation'],
                    lease_token=self.token,
                    capability_hash=CAPABILITY,
                    live_guard=lambda: {},
                    checker_registry={},
                )

            def products():
                return TrialProducts(self.trials)._products(
                    db, stored_trial, principal=self.owner, capability_hash=CAPABILITY
                )

            for entry_point in (cold_read, publication, products):
                with self.subTest(path=entry_point.__name__):
                    with self.assertRaisesRegex(PermissionError, NOT_PRODUCT):
                        entry_point()

    def test_valid_digest_materialization_drift_is_refused_before_binding(self):
        self.write_sql(
            'UPDATE improvement_trial_attempts SET materialization_hash=? WHERE trial_id=?',
            'e' * 64,
            self.identifier,
        )
        with self.assertRaises(improvement_store.ConflictError):
            self.bind()

    def test_slow_exact_replay_cannot_cross_run_deadline_or_closed_session(self):
        self.bind()
        blobs = self.session.assets.blobs
        original_read = blobs.read
        for ending in ('deadline', 'close'):
            with self.subTest(change=ending):
                clock = {'now': self.session.scope()['created_at'] + 1}

                def end_run_during_replay(*args):
                    data = original_read(*args)
                    # Reading the binding blob means the replay is under way: end the run now.
                    if b'"call_binding"' in data:
                        if ending == 'close':
                            self.session.close()
                        else:
                            clock['now'] = self.session.scope()['deadline_at']
                    return data

                with (
                    patch.object(session_time_module(), 'time', side_effect=lambda: clock['now']),
                    patch.object(blobs, 'read', side_effect=end_run_during_replay),
                ):
                    with self.assertRaises(PermissionError):
                        self.bind()


if __name__ == '__main__':
    unittest.main()
