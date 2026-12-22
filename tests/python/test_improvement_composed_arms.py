"""The reserved third (composed) arm, run through the real plan, view and admission owners.

The three-arm policy can only be chosen in the public create request, before the
immutable experiment definition exists; no frozen definition is patched afterwards.
Nothing here needs a native engine or a model. Where publication needs native
controls, the fixtures use declared synthetic stand-ins that never execute.

test_improvement_recipe_composed borrows several ComposedArmTests methods, so any
new helper those methods call lives at module level.
"""

from _paths import ROOT, SERVER  # noqa: F401

import contextlib
import importlib
import json
import time
import types
import unittest
from unittest.mock import patch

import improvement_comparison_plans as comparison_plans
import improvement_native_decisions as native_decisions
import improvement_native_trace_checks as trace_checks
import improvement_operation_profile as operation_profile
import improvement_operation_runner as operation_runner
import improvement_operation_tasks as operation_tasks
import improvement_semantic_review as semantic_review
import improvement_store as IM
import improvement_views as views_module
import test_improvement_comparison_plans as plans_fixture
import test_improvement_compositions as publication_fixture
import test_improvement_compose_admission as admission_fixture
import test_improvement_native_trace_checks as native_fixture
from test_improvement_operation_profile2 import EngineeringOperationBinding

THREE_ARM_POLICY = 'two_proposals_and_one_compose'
CREATE_REQUEST = {
    'experiment_id': 'policy-experiment',
    'contract_id': 'policy-contract',
    'case_set_id': 'policy-cases',
    'base_bundle_id': 'policy-bundle',
    'expected_context_generation': 1,
    'repeat_policy': 'feasibility',
    'timeout_seconds': 120,
}
CAPABILITY = 'c' * 64
REVIEW_SESSION = 'synthetic-composed-review'
# Workspace input version per surface while materializing a view trial.
INPUT_VERSIONS = {'baseline': 5, 'operation': 2, 'view': 4}
ARM_TABLES = (
    'improvement_experiment_arms',
    'improvement_comparisons',
    'improvement_events',
    'improvement_trials',
    'agent_calls',
)


def create_request(body):
    """The real create-request normalizer of the plan owner."""
    return comparison_plans.ExperimentPlans._create_request(body)


def require_reserved_policy(test):
    """Stop at once if the create request does not know the three-arm policy yet."""
    asked = dict(CREATE_REQUEST, candidate_policy=THREE_ARM_POLICY)
    normalized = None
    with contextlib.suppress(ValueError):
        normalized = create_request(asked)
    test.assertIsNotNone(
        normalized, 'Explicit pre-observation composed-arm policy is not implemented'
    )
    test.assertEqual(normalized['candidate_policy'], THREE_ARM_POLICY)


DENIED = admission_fixture.DENIED


def store_connection(test):
    return contextlib.closing(test.store._conn())


def first_value(connection, sql, params=()):
    """The first column of the first row ``sql`` returns."""
    return connection.execute(sql, params).fetchone()[0]


def stored_definition(connection):
    return json.loads(
        first_value(connection, 'SELECT definition_json FROM improvement_experiments')
    )


def experiment_row(connection):
    return dict(connection.execute('SELECT * FROM improvement_experiments').fetchone())


def shared_source_grant(publisher_id):
    """Let a second owner identity of the same brain read the first owner's sources.

    This is trusted-host injection applied before any context or input is frozen. The
    real file observer still reads and rechecks every byte, path and source-owner pin;
    only the caller identity is widened, and only to these two owners of one brain.
    """
    from improvement_trial_file_sources import BrainFileFixtures

    genuine_observe = BrainFileFixtures.__call__
    # The first caller ever seen is taken as the owner of the sources.
    seen = {}

    def observe_shared(observer, principal, refs, **keywords):
        source_owner = seen.setdefault('owner', principal)
        allowed = principal.kind == 'owner' and principal.brain_id == source_owner.brain_id
        if not (allowed and principal.id in (source_owner.id, publisher_id)):
            raise PermissionError('synthetic_shared_source_scope_denied')
        return genuine_observe(observer, source_owner, refs, **keywords)

    return patch.object(BrainFileFixtures, '__call__', observe_shared)


def review_assessment():
    return IM._json(
        {
            'version': 1,
            'verdict': 'pass',
            'summary': 'Synthetic unexecuted independent meaning assessment; no business evidence.',
            'findings': [],
        }
    )


def input_version(pin, surface):
    return INPUT_VERSIONS[surface]


class SemanticReviewDouble:
    """Feeds typed fake SDK messages through the real semantic review owner.

    Only the verifier, format and predicate controls the composer fixture already
    declares are synthetic. Product, currency, evidence and view gates all run for real.
    """

    def __init__(self, test, pin, workspace, before_engine_start):
        self.test = test
        self.pin = pin
        self.workspace = workspace
        self.before_engine_start = before_engine_start

    def verify(self):
        return {'supported': True, 'capability_hash': CAPABILITY}

    def _check_manifest(self, receipt):
        manifest = self.workspace.validate(receipt)
        request = manifest['request']
        self.test.assertEqual((manifest['version'], request['kind']), (2, 'semantic'))
        self.test.assertEqual(request['candidate_id'], self.test.candidate['id'])
        return manifest

    def _profile(self, receipt):
        profile = operation_profile.OperationProfile(
            self.pin, self.workspace, receipt, CAPABILITY, before_query=self.before_engine_start
        )
        binding = patch(
            'improvement_native_profile.NativeProfileBinding', EngineeringOperationBinding
        )
        with binding:
            profile.bind_native_runtime(
                object(), environment={'engineering': 'unexecuted semantic binding only'}
            )
        profile.options(
            types.SimpleNamespace(cwd=receipt['path'], session_id=None, _on_stderr=lambda _: None)
        )
        return profile

    def _signals(self, profile):
        from claude_agent_sdk import AssistantMessage, ResultMessage, SystemMessage

        tools = native_fixture.TOOLS[:1]
        conversation = (
            SystemMessage('init', {'session_id': REVIEW_SESSION, 'tools': tools}),
            AssistantMessage([], model=self.pin['model'], session_id=REVIEW_SESSION),
            ResultMessage('success', 1, 1, False, 1, REVIEW_SESSION, result=review_assessment()),
        )
        return [signal for message in conversation for signal in profile.observe(message)]

    def _lease_check(self, receipt):
        """A ``current`` callback that proves the operation's lease is still held."""
        test = self.test

        def still_leased(connection, joined):
            execution = test.execution
            record = execution._row(connection, test.owner, receipt['operation_id'])
            token = execution._attempt(connection, record)['lease_token']
            execution._leased(
                connection, test.owner, record['id'], record['generation'], token, time.time()
            )
            execution._current(connection, test.owner, record)
            return 'allow'

        return still_leased

    def _packets(self, profile, receipt, input_hash):
        """Build the synthetic native trace and stamp the declared capability on it."""
        pin = self.pin
        draft = native_fixture.trace('operation', receipt, pin, system_prompt=profile.system_prompt)
        profile._native_binding.delivery = native_fixture.delivery(
            'operation', receipt, draft, profile.user_prompt(), input_hash
        )
        packets = native_fixture.trace(
            'operation', receipt, pin, self._signals(profile), profile.system_prompt
        )
        bodies = (packet['body'] for packet in packets)
        ready = next(body for body in bodies if body['type'] == 'worker_ready')
        ready['capability_hash'] = CAPABILITY
        return packets

    def _persist_decisions(self, packets, profile, receipt, input_hash):
        owner = self.test.owner
        checked = trace_checks.validate_native_trace(
            packets,
            kind='operation',
            receipt=receipt,
            pin=self.pin,
            capability_hash=CAPABILITY,
            system_prompt=profile.system_prompt,
            user_prompt=profile.user_prompt(),
            data_hash=input_hash,
        )
        scope = native_decisions.attempt_scope(
            kind='operation',
            brain_id=owner.brain_id,
            receipt=receipt,
            config_pin=self.pin,
            capability_hash=CAPABILITY,
        )
        store = native_decisions.NativeImageDecisionStore(self.test.assets)
        lease_check = self._lease_check(receipt)
        for joined in checked['joins']:
            store.persist(owner, joined, scope_hash=scope, current=lease_check)

    async def execute(self, request, receipt, *, on_closing_observations=None):
        input_hash = self._check_manifest(receipt)['request']['input_hash']
        profile = self._profile(receipt)
        await profile.before_query()
        self.test.semantic_queries += 1
        packets = self._packets(profile, receipt, input_hash)
        self._persist_decisions(packets, profile, receipt, input_hash)
        for packet in packets:
            yield packet
        self.test.assertTrue(callable(on_closing_observations))
        await on_closing_observations(())


class ComposedPolicyTests(unittest.TestCase):
    def setUp(self):
        require_reserved_policy(self)

    def fixture(self):
        plan_tests = plans_fixture.ComparisonPlanTests()
        plan_tests.setUp()

        def cleanup():
            self.assertTrue(plan_tests.doCleanups(), 'Actual plan fixture cleanup failed')

        self.addCleanup(cleanup)
        return plan_tests

    def test_actual_old_create_stays_two_and_explicit_new_create_reserves_three_before_observations(
        self,
    ):
        side_tables = ('improvement_trials', 'agent_calls', 'improvement_trial_observations')
        created_sql = "SELECT * FROM improvement_events WHERE operation='experiment_owner_create'"
        # Without the policy field the historical two tests apply; with it, three.
        for reserved, tests_wanted in ((False, 2), (True, 3)):
            with self.subTest(reserved=reserved):
                plan_tests = self.fixture()

                def side_counts():
                    return tuple(plan_tests.count(table) for table in side_tables)

                plans = plan_tests.plans()
                policy = {'candidate_policy': THREE_ARM_POLICY} if reserved else {}
                request = plan_tests.request(**policy)
                counts_before = side_counts()
                created = plans.create(
                    plan_tests.owner, request, event_key='owner-reserved-composed-policy'
                )
                with store_connection(plan_tests) as connection:
                    row = experiment_row(connection)
                    event = connection.execute(created_sql).fetchone()
                definition = json.loads(row['definition_json'])

                self.assertEqual(definition['decision_policy']['multiple_tests'], tests_wanted)
                self.assertEqual(row['definition_hash'], IM._hash(definition))
                self.assertEqual(event['request_hash'], IM._hash(request))
                self.assertEqual(json.loads(event['result_json']), created)
                # Making the plan neither observes a source nor runs anything.
                self.assertEqual(counts_before, side_counts())
                if not reserved:
                    historical = plan_tests.h.definition()
                    historical['decision_policy']['multiple_tests'] = 2
                    self.assertEqual(
                        definition,
                        historical,
                        'A two-arm create keeps the historical definition exactly',
                    )

    def test_closed_policy_does_not_accept_arbitrary_budget_or_readiness_fields(self):
        self.assertEqual(create_request(CREATE_REQUEST), CREATE_REQUEST)
        reserved = dict(CREATE_REQUEST, candidate_policy=THREE_ARM_POLICY)
        self.assertEqual(create_request(reserved), reserved)
        rejected_extras = [
            {'candidate_policy': True},
            {'candidate_policy': 'three_proposals'},
            {'candidate_policy': 'two_proposals'},
            {'multiple_tests': 3},
            {'candidate_policy': THREE_ARM_POLICY, 'multiple_tests': 3},
            {'candidate_policy': THREE_ARM_POLICY, 'native_ready': True},
        ]
        for extra in rejected_extras:
            with self.subTest(changed=extra), self.assertRaises(ValueError):
                create_request({**CREATE_REQUEST, **extra})

    def test_actual_state_reconstructs_reserved_policy_and_cold_create_replay_cannot_refresh_it(
        self,
    ):
        plan_tests = self.fixture()
        plans = plan_tests.plans()
        request = plan_tests.request(candidate_policy=THREE_ARM_POLICY)
        create_key = 'owner-frozen-three-hypotheses'
        created = plans.create(plan_tests.owner, request, event_key=create_key)
        owner, experiment_id = plan_tests.owner, request['experiment_id']
        with store_connection(plan_tests) as connection:
            record, prepared = plans._state(
                connection, owner, experiment_id, created['generation'], unsealed=True
            )
            definition = prepared[0]
            self.assertEqual(definition['decision_policy']['multiple_tests'], 3)
            snapshot = dict(record)
            self.assertEqual(IM._hash(definition), record['definition_hash'])

        plan_tests.host.revoke(
            owner, experiment_id, expected_generation=1, event_key='revoke-after-policy-create'
        )
        # After the revoke, the very same create is answered from history alone: nothing is
        # observed and nothing is decrypted.
        refresh_refused = AssertionError('Cold policy replay cannot refresh sources')
        decrypt_refused = AssertionError('Cold policy replay cannot decrypt')
        with (
            patch.object(plan_tests.host, '_snapshot_observe', side_effect=refresh_refused),
            patch.object(plan_tests.assets.blobs, 'read', side_effect=decrypt_refused),
        ):
            self.assertEqual(plans.create(owner, request, event_key=create_key), created)
        with store_connection(plan_tests) as connection:
            self.assertEqual(experiment_row(connection), snapshot)
        # A new event key may not hand out the three-hypothesis budget a second time.
        with self.assertRaises((PermissionError, IM.ConflictError)):
            plans.create(owner, request, event_key='new-request-cannot-regrant-three-hypotheses')


class ComposedArmTests(unittest.IsolatedAsyncioTestCase):
    _publication = publication_fixture.CompositionTests
    new_fixture = _publication.new_fixture
    close_services = _publication.close_services
    output = _publication.output
    adapter = _publication.adapter
    service = _publication.service
    compose = _publication.compose
    rows = _publication.rows

    def setUp(self):
        require_reserved_policy(self)
        freeze = getattr(views_module.EffectiveViews, 'freeze_comparison', None)
        self.assertTrue(callable(freeze))
        self.module = importlib.import_module('improvement_compositions')
        self.services = []
        self.addAsyncCleanup(self.close_services)
        self.semantic_queries = 0

    async def published(self, *, reserve_three=True, publisher_id=None):
        # The owner's public create request is the only place the policy goes in, ahead of
        # the real create. Definition, hash, policy and observations are never touched after.
        plan_class = plans_fixture.ComparisonPlanTests
        plain_request = plan_class.request
        extra = {'candidate_policy': THREE_ARM_POLICY} if reserve_three else {}

        def owner_request(fixture, **changes):
            return {**plain_request(fixture, **changes), **extra}

        if publisher_id is not None:
            self.enterContext(shared_source_grant(publisher_id))
        with patch.object(plan_class, 'request', owner_request):
            self.new_fixture()
        subject = self.service()
        self.raw = json.dumps(self.output(), ensure_ascii=False)
        from resonance_store import Principal

        publisher = (
            self.owner
            if publisher_id is None
            else Principal('owner', publisher_id, self.owner.brain_id)
        )
        staged = await self.compose(subject, owner=publisher)
        self.assertEqual(staged['status'], 'candidate_staged', staged)
        # The composed candidate is the newest row and the third arm of the experiment.
        newest = self.rows('improvement_skill_candidates')[-1]
        self.assertEqual(newest['ordinal'], 3)
        self.candidate, self.plans = newest, self.execution.plans
        return subject, staged

    def generation(self):
        record = self.plans.records.get(self.owner, self.saved['experiment_id'])
        return record['generation']

    def exact_diff(self):
        draft = self.candidate
        return self.plans.authoring.authorize_diff(
            self.owner,
            draft['id'],
            expected_generation=draft['base_generation'],
            before_hash=draft['base_hash'],
            after_hash=draft['content_hash'],
            event_key='owner-composed-exact-diff',
        )

    def bind(self, authority, *, key='owner-bind-checked-composed-arm'):
        return self.plans.bind_arm(
            self.owner,
            self.saved['experiment_id'],
            self.candidate['id'],
            authority['authority_id'],
            expected_generation=self.generation(),
            event_key=key,
        )

    def frozen(self, bound):
        try:
            comparison = self.plans.freeze(
                self.owner,
                self.saved['experiment_id'],
                3,
                'tuning',
                expected_generation=bound['generation'],
                event_key='owner-freeze-composed-tuning',
            )
        except ValueError as error:
            self.fail(f'Valid reserved composed arm cannot freeze: {error}')
        return comparison

    def metadata_counts(self):
        return tuple(len(self.rows(table)) for table in ARM_TABLES)

    def assert_counts_unchanged(self, counts):
        self.assertEqual(self.metadata_counts(), counts)

    @contextlib.contextmanager
    def metadata_unchanged(self):
        """Count the arm metadata rows on the way in and require the same counts on the way out."""
        counts = self.metadata_counts()
        yield
        self.assert_counts_unchanged(counts)

    def assert_queries(self, engine, semantic):
        """How many compose engine queries and semantic review queries ran in total."""
        self.assertEqual((self.queries, self.semantic_queries), (engine, semantic))

    def semantic_adapter(self, pin, *, workspace, before_engine_start):
        return SemanticReviewDouble(self, pin, workspace, before_engine_start)

    def semantic(self):
        execution = self.execution
        runner = operation_runner.OperationRunner(execution, adapter_factory=self.semantic_adapter)
        tasks = operation_tasks.OperationTasks(execution, runner)
        review = semantic_review.SemanticReview(execution, tasks)
        self.services.append(review)
        return review

    async def test_budget_two_published_draft_is_readable_but_cannot_bind_arm_three(self):
        await self.published(reserve_three=False)
        authoring = self.plans.authoring
        draft = self.candidate
        with store_connection(self) as connection:
            state = authoring._state(
                connection,
                self.owner,
                self.saved['experiment_id'],
                draft['target_id'],
                draft['base_revision_id'],
                draft['base_hash'],
            )
            observed_state, base = authoring.observe(self.owner, state['target'])
            proposal = authoring.read_proposal(
                connection, self.owner, draft, state, observed_state, base
            )
            definition = stored_definition(connection)
        self.assertEqual(proposal['provenance']['version'], 2)
        self.assertEqual(definition['decision_policy']['multiple_tests'], 2)

        authority = self.exact_diff()
        counts, generation = self.metadata_counts(), self.generation()
        with self.assertRaises(DENIED):
            self.bind(authority)
        self.assert_counts_unchanged(counts)
        self.assertEqual(self.generation(), generation)
        self.assertEqual(self.queries, 1)

    async def test_reserved_three_requires_new_exact_diff_and_cannot_run_without_independent_semantic_view(
        self,
    ):
        from improvement_experiment_admission import ExperimentAdmission
        from improvement_claude import ClaudeTrialAdapter

        await self.published()
        arm_sql = 'SELECT {} FROM improvement_experiment_arms WHERE ordinal=?'
        with store_connection(self) as connection:
            first_arm_authority = first_value(connection, arm_sql.format('authority_id'), (1,))
        # What the owner granted over an original proposal's region says nothing about the
        # composed bytes.
        with self.metadata_unchanged(), self.assertRaises(DENIED):
            self.bind(
                {'authority_id': first_arm_authority}, key='deny-original-region-on-composed-bytes'
            )

        bound = self.bind(self.exact_diff())
        self.assertEqual(bound['ordinal'], 3)
        with store_connection(self) as connection:
            envelope_json = first_value(connection, arm_sql.format('envelope_json'), (3,))
            authority = self.plans.authoring.records._authority(
                connection, self.owner.brain_id, bound['authority_id']
            )
            self.assertEqual(authority['kind'], 'exact_diff')
            self.assertEqual(authority['candidate_id'], self.candidate['id'])
            self.assertEqual(json.loads(envelope_json)['semantic_status'], 'unreviewed')

        frozen = self.frozen(bound)
        views = views_module.EffectiveViews(self.plans, self.semantic())
        counts = self.metadata_counts()
        with self.assertRaises(DENIED):
            views.freeze_comparison(
                self.owner,
                frozen['comparison_id'],
                expected_generation=self.generation(),
                event_key='no-inherited-semantic-pass-for-compose',
            )
        self.assert_counts_unchanged(counts)

        with store_connection(self) as connection:
            comparison = connection.execute(
                'SELECT * FROM improvement_comparisons WHERE id=?', (frozen['comparison_id'],)
            ).fetchone()
            matrix_bytes = self.assets.blobs.read(
                self.owner.brain_id, comparison['matrix_blob_hash']
            )
        matrix = json.loads(matrix_bytes)
        self.assertEqual(matrix['ordinal'], 3)

        # The legacy admission path must not let arm 3's baseline cells skip the fresh
        # semantic and view checks. No fake native gate is offered here.
        import improvement_experiment_protocol as protocol

        cell_variants = (
            protocol.matrix_cell(matrix, position)['variant']
            for position in range(comparison['cell_count'])
        )
        baseline_cell = next(
            position for position, variant in enumerate(cell_variants) if variant == 'baseline'
        )
        verifier_reached = AssertionError('Unreviewed arm3 reached native verifier')
        with (
            patch.object(ClaudeTrialAdapter, 'verify', side_effect=verifier_reached),
            self.assertRaises(DENIED),
        ):
            ExperimentAdmission(self.plans).admit(
                self.owner,
                self.saved['experiment_id'],
                frozen['comparison_id'],
                baseline_cell,
                expected_generation=self.generation(),
                event_key='deny-unreviewed-composed-baseline-fallback',
            )
        self.assert_counts_unchanged(counts)
        self.assertEqual(self.semantic_queries, 0)

    async def test_real_selector_requires_new_tuning_evidence_and_keeps_baseline_available(self):
        await self.published()
        self.frozen(self.bind(self.exact_diff()))
        counts, generation = self.metadata_counts(), self.generation()
        claims = self.rows('improvement_qualification_claims')
        experiment_id = self.saved['experiment_id']

        try:
            with self.assertRaisesRegex(PermissionError, 'report_unavailable'):
                self.plans.select(
                    self.owner,
                    experiment_id,
                    'candidate',
                    ordinal=3,
                    expected_generation=generation,
                    event_key='deny-composed-selection-without-new-report',
                )
        except ValueError as error:
            self.fail(
                f'Actual selector rejects supported third-arm shape before evidence gate: {error}'
            )
        with self.assertRaisesRegex(PermissionError, 'final_selection_unavailable'):
            self.plans.freeze(
                self.owner,
                experiment_id,
                3,
                'final',
                expected_generation=generation,
                event_key='deny-composed-final-without-selection',
            )
        self.assert_counts_unchanged(counts)
        self.assertEqual(self.rows('improvement_experiment_selections'), [])
        self.assertEqual(self.rows('improvement_qualification_claims'), claims)

        def keep_baseline():
            return self.plans.select(
                self.owner,
                experiment_id,
                'keep_base',
                ordinal=None,
                expected_generation=generation,
                event_key='owner-keep-baseline-after-composed-draft',
            )

        kept = keep_baseline()
        (selection,) = self.rows('improvement_experiment_selections')
        self.assertEqual((selection['choice'], selection['ordinal']), ('keep_base', None))
        self.assertEqual((kept['phase'], kept['stop_kind']), ('stopping', 'completed'))
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='off-after-composed-baseline-choice'
        )
        # With the policy off, the same request replays from history without decrypting.
        no_decrypt = AssertionError('Historical baseline choice cannot decrypt')
        with patch.object(self.assets.blobs, 'read', side_effect=no_decrypt):
            self.assertEqual(keep_baseline(), kept)
        self.assert_queries(1, 0)

    async def test_same_brain_account_owner_publisher_has_consistent_actual_compose_actor_lineage(
        self,
    ):
        from improvement_experiment_lineage import _composed_owner

        await self.published(publisher_id='second-trusted-owner')
        (publication,) = self.rows('improvement_compositions')
        brain_id = self.owner.brain_id
        draft = self.candidate
        with store_connection(self) as connection:
            granted_by = first_value(
                connection,
                'SELECT actor FROM improvement_compose_authorizations WHERE id=?',
                (publication['authorization_id'],),
            )
            requested_by = first_value(
                connection,
                'SELECT actor FROM improvement_events WHERE event_key=?',
                (draft['owner_event_key'],),
            )
            self.assertNotEqual(granted_by, requested_by)
            self.assertEqual(requested_by, 'owner:second-trusted-owner')
            definition = stored_definition(connection)
            try:
                _composed_owner(connection, brain_id, draft, definition)
            except PermissionError as error:
                self.fail(f'Actual same-brain owner publication is unreadable: {error}')

            # Inside a savepoint, aim the compose call at a foreign operation, make sure the
            # lineage refuses it, and throw the edit away again.
            connection.execute('SAVEPOINT call_drift')
            try:
                connection.execute(
                    "UPDATE agent_calls SET mirror_ref='improvement_operation:foreign' WHERE purpose='improve_compose'"
                )
                with self.assertRaises(IM.ConflictError):
                    _composed_owner(connection, brain_id, draft, definition)
            finally:
                connection.execute('ROLLBACK TO call_drift')
                connection.execute('RELEASE call_drift')
        self.assert_queries(1, 0)

    async def test_fresh_semantic_exact_view_and_actual_attempt_run_ownership_preserve_typed_three_cold_lineage(
        self,
    ):
        await self.published()
        from improvement_claude import ClaudeTrialAdapter
        from improvement_comparison_schedule import ComparisonSchedule
        from improvement_view_admission import ViewExperimentAdmission
        from improvement_view_lineage import load_view_lineage

        bound = self.bind(self.exact_diff())
        self.assertEqual(bound['ordinal'], 3)
        frozen = self.frozen(bound)
        comparison_id = frozen['comparison_id']
        experiment_id = self.saved['experiment_id']
        draft = self.candidate

        semantic = self.semantic()
        reviewed = await semantic.review(
            self.owner,
            draft['id'],
            expected_generation=self.generation(),
            event_key='independent-review-composed-draft',
        )
        evidence = semantic.current_evidence(self.owner, draft['id'])
        expected_evidence = (
            (evidence['receipt_id'], reviewed['receipt_id']),
            (evidence['assessment']['verdict'], 'pass'),
            (evidence['dependencies']['verdict'], 'pass'),
            (evidence['native_result_version'], 2),
            (evidence['native_verdict'], 'unknown'),
        )
        for actual, wanted in expected_evidence:
            self.assertEqual(actual, wanted)
        self.assertEqual(
            evidence['verdict'], 'unknown', 'Observational unknowns must not become an overall pass'
        )
        native = {check['id']: check['verdict'] for check in evidence['native_checks']}
        passing = ('native_qualification', 'native_trace', 'native_authorization')
        for check_id in passing + ('native_input_delivery',):
            self.assertEqual(
                native[check_id],
                'pass',
                'Only the declared synthetic storage predicate passes here',
            )

        views = views_module.EffectiveViews(self.plans, semantic)
        view_metadata = views.freeze_comparison(
            self.owner,
            comparison_id,
            expected_generation=self.generation(),
            event_key='owner-freeze-independent-composed-view',
        )
        brain_id = self.owner.brain_id
        for variant, blob_key in (('baseline', 'base_hash'), ('candidate', 'content_hash')):
            view = views.load_current(self.owner, comparison_id, variant)
            self.assertEqual(view.manifest['arm_ordinal'], 3)
            self.assertEqual(view.manifest['semantic']['receipt_id'], reviewed['receipt_id'])
            self.assertEqual(view.observational_unknowns, ('actual_input_use', 'actual_reasoning'))
            self.assertEqual(view.content, self.assets.blobs.read(brain_id, draft[blob_key]))

        attempts = self.plans.admission.trials
        schedule = ComparisonSchedule(self.plans, attempts)
        admission = ViewExperimentAdmission(self.plans, views, schedule)

        def admit(event_key):
            return admission.admit_next(
                self.owner,
                experiment_id,
                comparison_id,
                expected_generation=self.generation(),
                event_key=event_key,
            )

        def verifier_says(answer):
            return patch.object(ClaudeTrialAdapter, 'verify', return_value=answer)

        with (
            self.metadata_unchanged(),
            verifier_says({'supported': False}),
            self.assertRaises(ValueError),
        ):
            admit('unqualified-composed-view-refused')

        # The verifier and the format are the only declared stand-ins. Trial, call, link,
        # lease and workspace are all real; no query runs and no source gets qualified.
        with verifier_says({'supported': True, 'capability_hash': CAPABILITY}):
            admitted = admit('synthetic-owned-composed-view-admission')
        request, trial_id = admitted.request, admitted.trial_id
        self.assertEqual((request['version'], request['lineage']['arm_ordinal']), (4, 3))
        self.assertEqual(request['lineage']['candidate_id'], draft['id'])
        self.assertEqual(request['view']['binding_hash'], view_metadata['binding_hash'])

        def lineage(connection, current):
            return load_view_lineage(
                connection,
                brain_id,
                request,
                blobs=self.assets.blobs,
                current=current,
                require_link=True,
                trial_id=trial_id,
            )

        claimed = attempts.claim(self.owner, trial_id, expected_generation=1)
        lease = claimed['lease_token']
        receipt = None
        try:
            context = self.execution.host.context_loader(self.owner, request)
            with patch('improvement_native_formats.input_version', side_effect=input_version):
                manifest = attempts.materialize(
                    self.owner,
                    trial_id,
                    expected_generation=claimed['generation'],
                    lease_token=lease,
                    baseline_context=context,
                )
                self.assertEqual(manifest['version'], 4)
                self.assertEqual(manifest['effective_view'], request['view'])
                resolved = views.load_current(self.owner, comparison_id, request['variant'])
                self.assertEqual(manifest['assets'][0]['content'].encode(), resolved.content)
                receipt = attempts.workspace.prepare(trial_id, 1, manifest)
                prepared = attempts.prepared(
                    self.owner,
                    trial_id,
                    expected_generation=claimed['generation'],
                    lease_token=lease,
                    receipt=receipt,
                )
            self.assertEqual(prepared['status'], 'prepared')
            with store_connection(self) as connection:
                proof = lineage(connection, current=True)
                call = connection.execute(
                    'SELECT c.* FROM agent_calls c JOIN improvement_trial_attempts a ON a.call_id=c.id '
                    'WHERE a.trial_id=?',
                    (trial_id,),
                ).fetchone()
            self.assertEqual(proof['definition']['decision_policy']['multiple_tests'], 3)
            self.assertEqual(proof['arm']['ordinal'], 3)
            self.assertEqual(call['purpose'], 'improve_probe')
            self.assertIsNone(call['engine_at'])
        finally:
            # The claimed attempt and its workspace are given back whatever happened above.
            latest = attempts.get(self.owner, trial_id)['generation']
            attempts.abort(
                self.owner,
                trial_id,
                expected_generation=latest,
                lease_token=lease,
                reason='cancelled',
            )
            attempts.cleanup_terminal(self.owner, trial_id)

        self.plans.authoring.records.revoke_authority(
            self.owner,
            bound['authority_id'],
            expected_generation=1,
            event_key='revoke-independent-composed-exact-diff',
        )
        with self.assertRaises(DENIED):
            views.load_current(self.owner, comparison_id, 'candidate')
        # With the authority gone, the cold lineage is still readable from history.
        observe_refused = AssertionError('Cold lineage cannot observe sources')
        with (
            patch.object(self.execution.host, '_snapshot_observe', side_effect=observe_refused),
            store_connection(self) as connection,
        ):
            self.assertEqual(lineage(connection, current=False)['arm']['ordinal'], 3)
        with store_connection(self) as connection:
            forged_owner_request = connection.execute(
                "SELECT 1 FROM improvement_events WHERE operation='skill_candidate_owner_request' "
                "AND json_extract(result_json,'$.candidate_id')=?",
                (draft['id'],),
            ).fetchone()
        self.assertIsNone(
            forged_owner_request, 'Typed composition must not forge an ordinary owner-request event'
        )
        self.assert_queries(1, 1)


if __name__ == '__main__':
    unittest.main()
