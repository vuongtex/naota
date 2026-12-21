"""Tying a genuinely prepared operation to a qualification attempt, and what guards that link.

The qualification Session fixture supplies the candidate and release observers. The proposing
operation is created and reserved straight through the records transaction: no faked verifier,
no trip through ordinary native admission. Pinning input version 1 keeps the test on the records
alone, so no SDK, CLI, account or provider is ever started.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import functools
import json
import subprocess
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import improvement_store
from improvement_assets import capture_source
from improvement_cases import CaseStore
from improvement_comparison_plans import ExperimentPlans
from improvement_operation_execution import OperationExecution
from improvement_operation_records import OperationRecords
from improvement_operation_results import OperationResults
from improvement_qualification_records import read_attempt
from improvement_skill_candidates import SkillCandidates
from improvement_trial_file_sources import BrainFileFixtures
from improvement_trial_host import HostContextStore
from improvement_trial_service import OwnerTrialService
import test_improvement_qualification_session as session_cases
import test_improvement_trial_associations as association_cases

# Captured at import, before any test swaps subprocess out.
ORIGINAL_SUBPROCESS = {'run': subprocess.run, 'Popen': subprocess.Popen}

ACL_TOOLS = ('whoami', 'whoami.exe', 'icacls', 'icacls.exe')
CAPABILITY = 'c' * 64
PLAN_ID = 'association-experiment'
SKILL_TEXT = (
    b'---\nname: Owner report\ndescription: Summarize an authorized fixture.\n---\n'
    b'Retain owner rules.\n'
)
SOURCE_REF = 'brain-file:reports/source.txt'
SOURCE_METADATA = {
    'timezone': 'UTC',
    'data_period': 'engineering-period',
    'cutoff': '2026-10-22T00:00:00+00:00',
    'schema': 'text/plain',
    'freshness_policy': 'require_current_version',
}
ATTEMPT_EVENTS = "SELECT {} FROM improvement_events WHERE operation='native_qualification_attempt'"
RESERVED_UNUSED = ('reserved', None)


def _allow_acl_tools_only(real_call, command, *args, **kwargs):
    """subprocess stand-in: Windows ACL helpers pass through, everything else fails the test."""
    if Path(command[0]).name.lower() in ACL_TOOLS:
        return real_call(command, *args, **kwargs)
    raise AssertionError('No native, account or model process permitted by records fixture')


def _adopt_session(fixture, session):
    """Replacement for HostSnapshotTests.setUp that builds everything inside the Session.

    The association fixture keeps its own helper methods, while its owner, sources, blobs and
    database are all the Session's, so nothing it writes escapes the Session folder.
    """
    assets = session.assets
    brain = Path(session.principal.brain_id)
    fixture.root = session.root
    fixture.brain = brain
    fixture.owner = session.principal
    fixture.database = assets.store
    fixture.assets = assets
    fixture.blobs = assets.blobs
    fixture.cases = CaseStore(assets)

    skill_file = brain / 'skills' / 'report' / 'SKILL.md'
    skill_file.parent.mkdir(parents=True)
    skill_file.write_bytes(SKILL_TEXT)
    fixture.skill = skill_file
    source, raw = capture_source(brain, 'skill', 'report', pack_state_dir=fixture.root / 'packs')
    fixture.target = assets.capture(
        fixture.owner, source, raw, event_key='qualification-operation-target'
    )

    owner_rules = brain / 'owner.md'
    owner_rules.write_bytes(b'Synthetic complete owner instructions.\n')
    fixture.protected = owner_rules
    source_bytes = b'Private selected engineering fixture.\n'
    source_file = brain / 'reports' / 'source.txt'
    source_file.parent.mkdir()
    source_file.write_bytes(source_bytes)
    fixture.raw = source_bytes
    fixture.path = source_file
    fixture.ref = SOURCE_REF
    fixture.metadata = dict(SOURCE_METADATA)
    fixture.provider = BrainFileFixtures({SOURCE_REF: fixture.metadata})

    fixture.surface = {'kind': 'synthetic-owner-test', 'session_id': ''}
    fixture.engine = copy.deepcopy(session._pin)
    fixture.host = HostContextStore(
        assets,
        context_capture=fixture.context_capture,
        selected_engine=lambda: copy.deepcopy(fixture.engine),
        target_observer=fixture.targets,
        fixture_observer=fixture.provider,
    )


def _propose_request(definition, input_hash):
    return {
        'version': 1,
        'experiment_id': definition['experiment_id'],
        'context_id': definition['context_id'],
        'definition_hash': improvement_store._hash(definition),
        'kind': 'propose',
        'role': 'improver',
        'purpose': 'improve_propose',
        'candidate_id': None,
        'parent_id': None,
        'input_hash': input_hash,
    }


def _plan_definition(association, case_set, baseline):
    return {
        'experiment_id': PLAN_ID,
        'contract_id': association.saved['contract_id'],
        'case_set_id': case_set['case_set_id'],
        'base_bundle_id': baseline['bundle_id'],
        'expected_context_generation': 1,
        'repeat_policy': 'feasibility',
        'timeout_seconds': 300,
    }


class QualificationOperationBindingTests(unittest.TestCase):
    # test_improvement_qualification_product_boundaries borrows this setUp as is, so it may
    # only lean on module-level helpers, never on other methods of this class.
    def setUp(self):
        session_suite = session_cases.QualificationSessionTests()
        session_suite.setUp()
        self.addCleanup(session_suite.doCleanups)
        session = session_suite.open(maximum_queries=1)
        self.session = session
        self.owner = owner = session.principal
        self.assets = assets = session.assets
        self.store = store = assets.store
        # ACL commands for the workspace run for real; any other process aborts the test.
        # Nothing in this fixture calls or patches a verifier.
        for name, real_call in ORIGINAL_SUBPROCESS.items():
            gate = functools.partial(_allow_acl_tools_only, real_call)
            self.enterContext(patch.object(subprocess, name, side_effect=gate))

        def setup_inside_session(fixture):
            _adopt_session(fixture, session)

        snapshot_suite = association_cases.fixtures.HostSnapshotTests
        with patch.object(snapshot_suite, 'setUp', setup_inside_session):
            self.association = association_cases.AssociationTests()
            self.association.setUp()
        self.addCleanup(self.association.doCleanups)
        association = self.association
        self.host = association.host
        case_set = association.create()
        baseline = assets.create_bundle(
            owner,
            [association.f.target['revision_id']],
            event_key='qualification-operation-baseline-bundle',
        )
        skill_candidates = SkillCandidates(assets, pack_state_dir=session.root / 'packs')
        self.plans = ExperimentPlans(self.host, skill_candidates)
        self.plans.create(
            owner,
            _plan_definition(association, case_set, baseline),
            event_key='qualification-operation-plan',
        )
        self.trial_service = OwnerTrialService(self.host)
        self.execution = execution = OperationExecution(self.plans, self.trial_service)
        self.records = OperationRecords(assets)
        self.data = {'task': 'Return an engineering role artifact', 'evidence': []}
        input_hash = assets.blobs.write(owner.brain_id, improvement_store._json(self.data).encode())

        # Fixture plumbing, not admission: push the experiment into proposing by hand and
        # create plus reserve the operation within that one transaction.
        with store._Tx(store) as tx:
            tx.execute(
                "UPDATE improvement_experiments SET phase='proposing',generation=generation+1"
            )
            definition_json = tx.execute(
                'SELECT definition_json FROM improvement_experiments'
            ).fetchone()[0]
            created = self.records._create_in(
                tx,
                owner,
                _propose_request(json.loads(definition_json), input_hash),
                input_hash,
                expected_generation=2,
                event_key='qualification-operation-create',
            )
            reserved = self.records._reserve_attempt_in(
                tx,
                owner,
                created['operation_id'],
                expected_generation=1,
                event_key='qualification-operation-fixture-reservation',
            )
        self.identifier = operation_id = created['operation_id']
        self.enterContext(patch('improvement_native_formats.input_version', return_value=1))

        lease = execution.claim(owner, operation_id, expected_generation=reserved['generation'])
        self.token = lease['lease_token']
        lease_args = {'expected_generation': lease['generation'], 'lease_token': self.token}
        manifest = execution.materialize(owner, operation_id, **lease_args)
        self.receipt = execution.workspace.prepare(operation_id, 1, manifest)
        self.row = execution.prepared(owner, operation_id, receipt=self.receipt, **lease_args)
        self.assertEqual(manifest['version'], 1)
        self.assertEqual(manifest['data'], self.data)
        self.assertEqual(execution.workspace.validate(self.receipt), manifest)

    def bind(self):
        return self.session.bind_attempt(
            self.execution,
            self.owner,
            self.identifier,
            expected_generation=self.row['generation'],
            lease_token=self.token,
            capability_hash=CAPABILITY,
        )

    def latest_call_id(self):
        return self.row['attempts'][-1]['call_id']

    def assert_call_still_reserved(self):
        agent_call = self.execution.ledger.get(self.latest_call_id())
        self.assertEqual((agent_call['status'], agent_call['engine_at']), RESERVED_UNUSED)

    def count(self, sql):
        with closing(self.store._conn()) as db:
            return db.execute(sql).fetchone()[0]

    def expected_binding(self, call_id):
        operation_ref = f'improvement_operation:{self.identifier}'
        return {
            'version': 1,
            'domain': 'qualification',
            'run_hash': self.session.run_hash,
            'brain_id': self.owner.brain_id,
            'kind': 'operation',
            'subject_id': self.identifier,
            'attempt': 1,
            'request_hash': self.row['request_hash'],
            'workspace_hash': improvement_store._hash(self.receipt),
            'materialization_hash': self.receipt['input_hash'],
            'engine_config_hash': improvement_store._hash(self.session._pin),
            'capability_hash': CAPABILITY,
            'call_id': call_id,
            'call_binding': {
                'brain_id': self.owner.brain_id,
                'purpose': 'improve_propose',
                'context_ref': f'improvement:{PLAN_ID}',
                'mirror_ref': operation_ref,
                'reason_ref': f'{operation_ref}:attempt:1',
                'attempt': 1,
            },
        }

    def test_actual_prepared_operation_binds_once_and_cold_authenticates_exact_call(self):
        first = self.bind()
        self.assertEqual(self.bind(), first)
        self.assert_call_still_reserved()
        self.assertEqual(first, self.expected_binding(self.latest_call_id()))

        with closing(self.store._conn()) as db:
            event_rows = db.execute(ATTEMPT_EVENTS.format('result_json')).fetchall()
            self.assertEqual(len(event_rows), 1, 'exact replay must consume no second budget/event')
            self.assertEqual(db.execute('SELECT count(*) FROM agent_calls').fetchone()[0], 1)
        stored_hash = json.loads(event_rows[0][0])['blob_hash']
        blob_text = self.assets.blobs._path(self.owner.brain_id, stored_hash).read_text()
        self.assertTrue(blob_text.startswith('enc:'))
        self.assertNotIn(self.identifier, blob_text)
        workspace = self.execution.workspace
        self.assertTrue(workspace.cleanup_proven(self.identifier, 1, self.receipt))

        # After the Session closes, its archive on its own has to vouch for the binding.
        self.session.close()
        archive, archive_owner = self.session.open_forensic(
            self.session.root, expected_run_hash=self.session.run_hash
        )
        archived = read_attempt(
            archive,
            archive_owner,
            kind='operation',
            subject_id=self.identifier,
            attempt=1,
            capability_hash=CAPABILITY,
        )
        self.assertEqual(archived, first)
        with self.assertRaises(PermissionError):
            self.bind()

    def test_default_operation_products_refuse_actual_durable_run_before_and_after_binding(self):
        products = OperationResults(self.execution)
        product_paths = {
            'read': lambda: products.read(self.owner, self.identifier, 1),
            'finish': lambda: products.finish(
                self.owner,
                self.identifier,
                expected_generation=self.row['generation'],
                lease_token=self.token,
                capability_hash=CAPABILITY,
            ),
        }
        for stage in ('unlinked', 'linked'):
            if stage == 'linked':
                self.bind()
            for path, call in product_paths.items():
                with self.subTest(stage=stage, path=path):
                    with self.assertRaisesRegex(PermissionError, 'non_product_execution_domain'):
                        call()
        status = self.execution.get(self.owner, self.identifier)['status']
        self.assertEqual(status, 'prepared')
        self.assert_call_still_reserved()
        self.assertEqual(self.count('SELECT count(*) FROM improvement_operation_results'), 0)

    def test_actual_owner_source_drift_refuses_before_any_attempt_binding_event(self):
        edited = b'Changed complete owner instructions after preparation.\n'
        self.association.f.protected.write_bytes(edited)
        with self.assertRaises(improvement_store.ConflictError):
            self.bind()
        self.assertEqual(self.count(ATTEMPT_EVENTS.format('count(*)')), 0)
        self.assert_call_still_reserved()


if __name__ == '__main__':
    unittest.main()
