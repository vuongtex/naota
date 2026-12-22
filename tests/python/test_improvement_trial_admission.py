"""Owner trial admission from start to finish. Native availability is simulated and no real
query ever leaves the machine.

``AdmissionTests`` is also a fixture for other suites: the attributes set in setUp and the
public helpers (admit, count, assert_no_admission) must keep their names.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import json
import sqlite3
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from unittest.mock import patch

import test_improvement_trial_associations as association_fixture
import improvement_store as IM
from improvement_assets import capture_source
from improvement_claude import ClaudeTrialAdapter
from agent_ledger import CallLedger

try:
    import improvement_trial_admission as A
except ModuleNotFoundError:
    A = None

# Every table a single admission writes to. After a refusal they all have to be empty.
ADMISSION_TABLES = (
    'improvement_qualification',
    'improvement_qualification_claims',
    'improvement_trials',
    'agent_calls',
)
# These events are all written inside the admission transaction, so a failure on any one of
# them must undo the entire admission.
ADMISSION_EVENT_OPERATIONS = (
    'qualification_reserve',
    'trial_reserve',
    'trial_owner_plan',
    'trial_owner_start',
)
OWNER_EVENT_COUNT_SQL = (
    'SELECT COUNT(*) FROM improvement_events '
    "WHERE operation IN ('trial_owner_plan','trial_owner_start')"
)
EVENT_RESULTS_SQL = 'SELECT result_json FROM improvement_events WHERE operation=?'
NOT_PERMITTED = (ValueError, PermissionError)
FRESH_EXPERIMENT = 'fresh-source-experiment'


def forbid_native_probe(reason):
    """Make the native availability check fail the test as soon as anything reaches it."""
    return patch.object(ClaudeTrialAdapter, 'verify', side_effect=AssertionError(reason))


def probe_returning(answer, before_return):
    """A native probe stand-in that runs before_return() and then reports answer."""

    def probe(adapter):
        before_return()
        return answer

    return probe


def failing_event_trigger(operation):
    return (
        'CREATE TRIGGER fail_admission_event BEFORE INSERT ON improvement_events '
        "WHEN NEW.operation='" + operation + "' "
        "BEGIN SELECT RAISE(ABORT,'synthetic_admission_failure'); END"
    )


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(A, 'Atomic owner trial admission is missing')
        base = association_fixture.AssociationTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.f = base
        self.owner = base.owner
        self.host = base.host
        self.assets = base.f.assets
        self.store = base.store
        link = base.create()
        bundle_id = self.assets.create_bundle(
            self.owner, [base.f.target['revision_id']], event_key='admission-base-bundle'
        )['bundle_id']
        self.public = dict(
            event_key='owner-admit-case-1',
            experiment_id='association-experiment',
            contract_id=base.saved['contract_id'],
            case_set_id=link['case_set_id'],
            case_id='case-1',
            base_bundle_id=bundle_id,
            candidate_bundle_id=bundle_id,
            variant='baseline',
            repeat=1,
            timeout_seconds=120,
            expected_context_generation=1,
        )
        self.admission = A.TrialAdmission(self.host)
        self.verified = {'supported': True, 'reason': None, 'capability_hash': 'c' * 64}
        # Other suites stop `verify_patch` themselves, so it stays an attribute.
        self.verify_patch = patch.object(ClaudeTrialAdapter, 'verify', return_value=self.verified)
        self.addCleanup(self.verify_patch.stop)
        self.verify = self.verify_patch.start()

    # Public fixture helpers, called from other suites as well.

    def admit(self, **changes):
        request = dict(self.public)
        request.update(changes)
        return self.admission.admit(self.owner, request)

    def count(self, table):
        return self.f.count(table)

    def assert_no_admission(self):
        for table in ADMISSION_TABLES:
            self.assertEqual(self.count(table), 0, table)
        self.assertEqual(self.owner_event_total(), 0)

    # Helpers for this file only.

    def scalar(self, sql, *params):
        with closing(self.store._conn()) as db:
            return db.execute(sql, params).fetchone()[0]

    def owner_event_total(self):
        return self.scalar(OWNER_EVENT_COUNT_SQL)

    def event_results(self, operation):
        with closing(self.store._conn()) as db:
            rows = db.execute(EVENT_RESULTS_SQL, (operation,)).fetchall()
        return [json.loads(result) for (result,) in rows]

    def bundle_of(self, source, raw, capture_key, bundle_key, **capture_options):
        captured = self.assets.capture(
            self.owner, source, raw, event_key=capture_key, **capture_options
        )
        bundle = self.assets.create_bundle(
            self.owner, [captured['revision_id']], event_key=bundle_key
        )
        return captured, bundle

    def skill_source(self, slug):
        workspace = self.f.f
        return capture_source(
            workspace.brain, 'skill', slug, pack_state_dir=workspace.root / 'packs'
        )

    def refused_before_probe(self, reason, errors, **changes):
        """The request is rejected and the native availability check is never reached."""
        with forbid_native_probe(reason):
            self.assertRaises(errors, self.admit, **changes)

    def probe_while(self, probe, errors):
        with patch.object(ClaudeTrialAdapter, 'verify', probe):
            self.assertRaises(errors, self.admit)

    def test_admission_reserves_qualification_trial_and_call_without_reading_answers(self):
        workspace = self.f.f
        answer_digests = {IM._hash(case['answer']) for case in self.f.cases}
        with patch.object(workspace.blobs, 'read', wraps=workspace.blobs.read) as reads:
            admitted = self.admit()
        self.assertIsInstance(admitted, A.AdmittedTrial)
        request = admitted.request
        saved = self.admission.trials.get(self.owner, admitted.trial_id)
        self.assertEqual(saved['request'], request)
        self.assertEqual(
            (saved['status'], saved['generation'], saved['attempt']), ('reserved', 1, 1)
        )
        pins = request['pins']
        self.assertEqual(pins['contract_hash'], self.f.saved['manifest_hash'])
        self.assertEqual(pins['grant_hash'], self.f.binding['grant_hash'])
        self.assertEqual(pins['engine_config_hash'], IM._hash(workspace.engine))
        self.assertEqual(request['baseline_context_hash'], self.f.binding['baseline_context_hash'])
        self.assertEqual(self.count('improvement_qualification'), 1)
        self.assertEqual(self.count('agent_calls'), 1)
        self.assertEqual(self.count('improvement_case_exposures'), 0)
        digests_read = {call.args[1] for call in reads.call_args_list}
        self.assertFalse(answer_digests & digests_read)
        self.assertEqual(self.scalar('SELECT status FROM improvement_qualification'), 'reserved')
        self.assertEqual(self.scalar('SELECT engine_at FROM agent_calls'), None)
        start_results = self.event_results('trial_owner_start')
        self.assertEqual(set(start_results[0]), {'trial_id', 'reserve_event_key', 'plan_hash'})
        self.assertNotIn('private-owner-answer', json.dumps(start_results))
        again = self.admission.trials.reserve(
            self.owner, request, event_key=admitted.reserve_event_key
        )
        self.assertEqual(again['trial_id'], admitted.trial_id)

    def test_native_check_finishes_before_the_write_transaction_opens(self):
        probe_finished = []
        open_transaction = self.store._Tx

        def transaction_after_probe(store):
            self.assertTrue(
                probe_finished, 'Native preflight must finish before the writer transaction opens'
            )
            return open_transaction(store)

        def mark_probe_finished():
            self.assert_no_admission()
            probe_finished.append(True)

        with (
            patch.object(
                ClaudeTrialAdapter, 'verify', probe_returning(self.verified, mark_probe_finished)
            ),
            patch.object(self.store, '_Tx', transaction_after_probe),
        ):
            self.admit()

    def test_deadline_counts_from_the_end_of_the_native_probe(self):
        clock = {'now': 1000.0}
        slow_probe = probe_returning(self.verified, lambda: clock.update(now=2000.0))
        with (
            patch.object(A.time, 'time', side_effect=lambda: clock['now']),
            patch.object(ClaudeTrialAdapter, 'verify', slow_probe),
        ):
            admitted = self.admit()
        self.assertEqual(admitted.request['deadline_at'], 2120.0)

    def test_stored_plan_keeps_timeout_policy_and_pins(self):
        admitted = self.admit()
        recorded = self.event_results('trial_owner_plan')[0]
        self.assertIsNotNone(
            recorded.get('plan'),
            'A hash-only event cannot preserve the actual timeout and association plan',
        )
        plan = recorded['plan']
        self.assertEqual(plan['timeout_seconds'], 120)
        self.assertEqual(plan['pins'], admitted.request['pins'])
        for field in ('case_set_id', 'base_bundle_id'):
            self.assertEqual(plan[field], self.public[field])
        self.assertEqual(plan['timeout_policy']['version'], 1)
        self.assertEqual(recorded['plan_hash'], IM._hash(plan))

    def test_replay_hands_back_an_unmodified_copy_of_the_request(self):
        first = self.admit()
        untouched = copy.deepcopy(first.request)
        first.request['deadline_at'] = 1
        first.request['pins']['grant_hash'] = '0' * 64
        self.assertEqual(self.admit().request, untouched)

    def test_replay_after_revocation_skips_every_probe_and_keeps_the_deadline(self):
        first = self.admit()
        self.host.revoke(
            self.owner,
            self.public['experiment_id'],
            expected_generation=1,
            event_key='revoke-after-admit',
        )
        no_source_watch = AssertionError('Replay cannot observe sources')
        with (
            forbid_native_probe('Replay cannot probe native'),
            patch.object(self.host, 'live_guard', side_effect=no_source_watch),
            patch.object(A.time, 'time', return_value=time.time() + 10000),
        ):
            self.assertEqual(self.admit(), first)
        self.assertEqual(self.count('agent_calls'), 1)

    def test_replay_of_a_cancelled_trial_does_not_reopen_it(self):
        first = self.admit()
        trials = self.admission.trials
        trials.cancel(
            self.owner, first.trial_id, expected_generation=1, event_key='admission-cancel-slot'
        )
        with forbid_native_probe('No query retry'):
            self.assertEqual(self.admit(), first)
        self.assertEqual(trials.get(self.owner, first.trial_id)['status'], 'cancelled')
        self.assertEqual(self.count('agent_calls'), 1)

    # An earlier admission conflicts before any native check runs.

    def test_changed_payload_or_taken_slot_conflicts_before_native_probe(self):
        self.admit()
        with forbid_native_probe('Conflict must precede native'):
            self.assertRaises(IM.ConflictError, self.admit, timeout_seconds=121)
            self.assertRaises(IM.ConflictError, self.admit, event_key='different-key-same-slot')
        self.assertEqual(self.count('agent_calls'), 1)

    def test_experiment_plan_locks_the_timeout(self):
        self.admit()
        self.refused_before_probe(
            'Plan conflict precedes probe',
            IM.ConflictError,
            event_key='different-slot-new-timeout',
            case_id='case-2',
            timeout_seconds=121,
        )
        self.assertEqual(self.count('agent_calls'), 1)

    def test_experiment_plan_locks_the_case_set(self):
        self.admit()
        other_link = self.f.create(seed=48, event_key='admission-another-case-set')
        self.refused_before_probe(
            'Plan conflict precedes native',
            IM.ConflictError,
            event_key='other-slot-case-set',
            case_set_id=other_link['case_set_id'],
        )
        self.assertEqual(self.count('agent_calls'), 1)

    def test_further_slots_reuse_qualification_and_plan(self):
        first = self.admit()
        candidate = self.admit(event_key='owner-admit-candidate', variant='candidate')
        tuning = self.admit(event_key='owner-admit-tuning', case_id='case-0')
        self.assertNotEqual(first.trial_id, candidate.trial_id)
        self.assertEqual(first.request['qualification_id'], candidate.request['qualification_id'])
        self.assertNotIn('qualification_id', tuning.request)
        self.assertEqual(self.count('improvement_qualification'), 1)
        self.assertEqual(self.count('agent_calls'), 3)
        self.assertEqual(len(self.event_results('trial_owner_plan')), 1)

    # The native side is missing or misbehaves.

    def test_unsupported_or_malformed_capability_reserves_nothing(self):
        for reply in (
            {'supported': False, 'reason': 'unavailable'},
            {'supported': True},
            {'supported': 1, 'capability_hash': 'c' * 64},
        ):
            with (
                self.subTest(result=reply),
                patch.object(ClaudeTrialAdapter, 'verify', return_value=reply),
            ):
                self.assertRaises(NOT_PERMITTED, self.admit)
                self.assert_no_admission()

    def test_native_error_or_source_edit_during_check_leaves_nothing(self):
        native_down = OSError('synthetic unavailable native')
        with patch.object(ClaudeTrialAdapter, 'verify', side_effect=native_down):
            self.assertRaises(NOT_PERMITTED, self.admit)
        self.assert_no_admission()

        def owner_edits_protected_file():
            self.f.f.protected.write_bytes(
                b'Owner changed protected instructions during availability probe.'
            )

        self.probe_while(
            probe_returning(self.verified, owner_edits_protected_file),
            (IM.ConflictError, ValueError),
        )
        self.assert_no_admission()

    # Malformed or foreign requests are rejected ahead of the native check.

    def test_foreign_owner_stale_generation_and_injected_fields_are_refused(self):
        with forbid_native_probe('Invalid request cannot probe'):
            self.assertRaises(PermissionError, self.admission.admit, self.f.f.other, self.public)
            self.assertRaises(IM.ConflictError, self.admit, expected_context_generation=2)
            for smuggled in (
                {'pins': {}},
                {'qualification_id': 'forged'},
                {'deadline_at': time.time() + 300},
            ):
                self.assertRaises(ValueError, self.admit, **smuggled)
        self.assert_no_admission()

    def test_contract_outside_the_association_is_refused(self):
        unrelated = copy.deepcopy(self.f.contract)
        unrelated['objective'] = 'Different owner contract'
        saved = self.f.f.cases.put_contract(
            self.owner, unrelated, event_key='admission-other-contract'
        )
        self.refused_before_probe(
            'Association must precede probe', NOT_PERMITTED, contract_id=saved['contract_id']
        )
        self.assert_no_admission()

    def test_case_set_that_was_never_associated_is_refused(self):
        unlinked = self.f.f.cases.put_case_set(
            self.owner,
            [{**case, 'evaluator_refs': []} for case in self.f.cases],
            49,
            event_key='unassociated-admission-case-set',
        )
        with forbid_native_probe('Association must precede native'):
            with self.assertRaisesRegex(PermissionError, 'unassociated'):
                self.admit(case_set_id=unlinked['case_set_id'])
        self.assert_no_admission()

    def test_bundle_for_a_different_target_is_refused_as_base_or_candidate(self):
        second_skill = self.f.f.brain / 'skills/other/SKILL.md'
        second_skill.parent.mkdir()
        second_skill.write_bytes(
            b'---\nname: Other\ndescription: Another skill.\n---\nDifferent owner target.\n'
        )
        source, raw = self.skill_source('other')
        _, wrong_bundle = self.bundle_of(
            source, raw, 'admission-another-target', 'admission-another-target-bundle'
        )
        for field in ('base_bundle_id', 'candidate_bundle_id'):
            with self.subTest(field=field):
                self.refused_before_probe(
                    'Wrong bundle cannot probe',
                    PermissionError,
                    **{field: wrong_bundle['bundle_id']},
                )
        self.assert_no_admission()

    def test_checker_swapped_during_native_check_is_not_silently_accepted(self):
        with_checker = copy.deepcopy(self.f.contract)
        with_checker['criteria'][1].update(
            kind='host_checker',
            config={'checker_id': 'host-approved', 'version': '1', 'hash': 'd' * 64},
        )
        saved = self.f.f.cases.put_contract(
            self.owner, with_checker, event_key='admission-checker-contract'
        )
        checkers = {
            'host-approved': {
                'version': '1',
                'hash': 'd' * 64,
                'check': lambda *args: self.fail('Admission must not run checker'),
            }
        }
        associations = association_fixture.A.TrialCaseAssociations(
            self.host, checker_registry=checkers
        )
        link = associations.create(
            self.owner,
            self.public['experiment_id'],
            saved['contract_id'],
            self.f.cases,
            50,
            event_key='admission-checker-cases',
        )
        self.public.update(contract_id=saved['contract_id'], case_set_id=link['case_set_id'])
        self.admission = A.TrialAdmission(self.host, checker_registry=checkers)

        def swap_checker():
            checkers['host-approved']['check'] = lambda *args: self.fail(
                'Replacement checker must not run'
            )

        self.probe_while(probe_returning(self.verified, swap_checker), IM.ConflictError)
        self.assert_no_admission()

    def test_corrupt_target_blob_is_refused_before_native_probe(self):
        blobs = self.f.f.blobs
        genuine_read = blobs.read
        frozen = self.f.f.target['source_hash']

        def tampered_read(brain, digest):
            return b'not the frozen source' if digest == frozen else genuine_read(brain, digest)

        with patch.object(blobs, 'read', tampered_read):
            self.refused_before_probe('Corrupt baseline cannot probe', PermissionError)
        self.assert_no_admission()

    def test_numeric_enabled_flag_is_not_a_boolean_source(self):
        source, raw = self.skill_source('report')
        # The legacy capture accepts any truthy value in the dataclass field, yet a JSON number 1
        # still must not pass as a real boolean "enabled" on the source.
        _, legacy = self.bundle_of(
            replace(source, enabled=1), raw, 'legacy-numeric-enabled', 'legacy-enabled-bundle'
        )
        with self.assertRaisesRegex(PermissionError, 'baseline_revision_unavailable'):
            self.admit(base_bundle_id=legacy['bundle_id'], candidate_bundle_id=legacy['bundle_id'])
        self.assert_no_admission()

    def test_policy_turned_off_is_refused_before_native_probe(self):
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='admission-disable-policy'
        )
        self.refused_before_probe('Off policy cannot probe', PermissionError)
        self.assert_no_admission()

    # A failure inside the write transaction undoes all of it.

    def test_failure_at_any_admission_event_rolls_back_the_whole_admission(self):
        for operation in ADMISSION_EVENT_OPERATIONS:
            event_count = self.count('improvement_events')
            # Qualification events are written by a static CaseStore helper, so the failure comes
            # from a SQL trigger instead: it fires at the same storage point for every writer.
            with closing(self.store._conn()) as db:
                db.execute(failing_event_trigger(operation))
            try:
                with self.subTest(operation=operation):
                    self.assertRaises(sqlite3.IntegrityError, self.admit)
            finally:
                with closing(self.store._conn()) as db:
                    db.execute('DROP TRIGGER fail_admission_event')
            self.assert_no_admission()
            self.assertEqual(self.count('improvement_events'), event_count)

    def test_full_call_ledger_rolls_back_the_qualification_claim(self):
        with patch.object(CallLedger, 'reserve', return_value=None):
            self.assertRaises(IM.ConflictError, self.admit)
        self.assert_no_admission()

    def test_source_edit_after_trial_write_rolls_back_the_admission(self):
        write_event = self.assets._event

        def edit_after_trial_event(c, p, key, operation, payload, result):
            stored = write_event(c, p, key, operation, payload, result)
            if operation == 'trial_reserve':
                self.f.f.protected.write_bytes(b'Owner edited source during admission commit.')
            return stored

        with patch.object(self.assets, '_event', edit_after_trial_event):
            self.assertRaises((IM.ConflictError, ValueError), self.admit)
        self.assert_no_admission()

    def test_two_threads_with_one_event_key_get_one_trial_and_one_call(self):
        with ThreadPoolExecutor(max_workers=2) as workers:
            first, second = workers.map(lambda _: self.admit(), range(2))
        self.assertEqual(first, second)
        for table in ('agent_calls', 'improvement_trials', 'improvement_qualification'):
            self.assertEqual(self.count(table), 1)

    # The baseline must be current, and an outdated candidate stops being available.

    def fresh_experiment_after_source_edit(self):
        workspace = self.f.f
        workspace.skill.write_bytes(workspace.skill.read_bytes() + b'Current owner body change.\n')
        source, raw = self.skill_source('report')
        captured = self.assets.capture(
            self.owner, source, raw, expected_generation=1, event_key='admission-current-source'
        )
        self.host.create(
            self.owner,
            FRESH_EXPERIMENT,
            workspace.surface,
            [captured['target_id']],
            source_refs=self.f.refs,
            event_key='admission-fresh-context',
        )
        cases = []
        for number, (case, ref) in enumerate(zip(self.f.cases, self.f.refs)):
            snapshot = self.host.capture_snapshot(
                self.owner, FRESH_EXPERIMENT, ref, event_key=f'admission-fresh-snapshot-{number}'
            )
            cases.append({**case, 'snapshot_ids': [snapshot['snapshot_id']]})
        link = self.f.service.create(
            self.owner,
            FRESH_EXPERIMENT,
            self.f.saved['contract_id'],
            cases,
            48,
            event_key='admission-fresh-association',
        )
        return captured, link

    def test_stale_baseline_and_stale_candidate_are_both_unavailable(self):
        outdated_bundle = self.public['base_bundle_id']
        captured, link = self.fresh_experiment_after_source_edit()
        self.public.update(experiment_id=FRESH_EXPERIMENT, case_set_id=link['case_set_id'])
        with self.assertRaisesRegex(NOT_PERMITTED, 'baseline_revision_unavailable'):
            self.admit()
        current = self.assets.create_bundle(
            self.owner, [captured['revision_id']], event_key='admission-current-bundle'
        )
        self.public.update(base_bundle_id=current['bundle_id'], candidate_bundle_id=outdated_bundle)
        with self.assertRaisesRegex(NOT_PERMITTED, 'candidate_revision_unavailable'):
            self.admit()
        self.assert_no_admission()
        self.public['candidate_bundle_id'] = current['bundle_id']
        self.assertEqual(self.admit().request['pins']['base_bundle_hash'], current['manifest_hash'])


if __name__ == '__main__':
    unittest.main()
