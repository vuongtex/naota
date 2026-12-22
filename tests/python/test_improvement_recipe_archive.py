"""RecipeArchive.capture against the real SQL store, Fernet-encrypted blobs and source owners.

Every fixture here is synthetic storage, so passing says nothing about native readiness. A
capture writes one encrypted manifest pinned to the sources it came from; if a source drifts, a
grant is revoked or a blob reads back wrong while that write is in progress, no recipe may be
left behind.

Other suites build on this file: RecipeArchiveTests is used as a fixture (setUp, capture, rows,
decision, source, host, owner, store, assets), and semantic_capture and traced_selection_cells
are imported by name.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import copy, hashlib, importlib.util, json, threading, time, unittest
from unittest.mock import patch
import _paths  # noqa: F401  (puts server/ on sys.path)

from improvement_blobs import AssetUnavailable
from improvement_trial_semantics import capture_semantics
from improvement_trial_context import ContextSource, capture_context
import improvement_store
import test_improvement_improver_inputs as improver_input_cases
import test_improvement_preparation as preparation_cases
import test_improvement_experiment_selection as selection_cases
import test_improvement_host_snapshots as snapshot_cases

_SEED_CELLS = selection_cases.ExperimentSelectionTests.seed_technical_complete_cells

PLAN_ID = 'association-experiment'
ANCHOR = b'Retain owner rules.'
FAR_FUTURE = 4000000
THIRTY_DAYS = 2592000
TRIAL_REF_PINS = ('trial_id', 'attempt', 'result_id', 'result_hash', 'request_hash')

CAPTURE_RESULT_FIELDS = {
    'kind',
    'recipe_id',
    'manifest_hash',
    'experiment_id',
    'candidate_id',
    'authority_status',
    'business_proof',
}
NO_ENTRY_RESULT_FIELDS = {
    'kind',
    'experiment_id',
    'candidate_id',
    'source_basis_hash',
    'authority_status',
    'business_proof',
}
MANIFEST_FIELDS = {
    'version',
    'kind',
    'authorship',
    'recipe_id',
    'brain_id',
    'experiment_id',
    'context_id',
    'target_id',
    'base_revision_id',
    'candidate_id',
    'cue',
    'procedure',
    'applicability',
    'exclusions',
    'before_hash',
    'after_hash',
    'patch_hash',
    'provenance_hash',
    'source_basis',
    'source_basis_hash',
    'scope_hash',
    'engine_config',
    'engine_config_hash',
    'owner_rule_hash',
    'target_protected_hash',
    'source_authority_hash',
    'language',
    'trial_refs',
    'comparison',
    'verdict',
    'confidence_basis',
    'checked_at',
    'expires_at',
    'actor',
    'created_at',
}
SOURCE_BASIS_FIELDS = {
    'version',
    'candidate',
    'context',
    'preparation',
    'candidate_evidence_refs',
    'comparison_ref',
}
BASIS_CANDIDATE_FIELDS = {
    'id',
    'context_id',
    'experiment_id',
    'target_id',
    'base_revision_id',
    'base_hash',
    'content_hash',
    'patch_hash',
    'provenance_hash',
    'ordinal',
    'source_authority_hash',
}
BASIS_CONTEXT_FIELDS = {
    'context_id',
    'binding_hash',
    'scope_hash',
    'grant_hash',
    'context_generation',
    'policy_version',
    'engine_config_hash',
}
UNTESTED_CONFIDENCE = {
    'attribution': 'not_isolated',
    'candidate_outcome': 'unobserved',
    'evidence_class': 'technical',
    'business_proof': False,
    'transfer': 'unverified',
}


def semantic_capture(test, principal, surface, targets):
    """Context capture that also hands the owner file in as a protected semantic source."""
    captured = capture_context(
        [ContextSource('owner', test.brain, 'owner.md')], surface=surface, complete_plan=True
    )
    owner_entry = captured['sources'][0]
    owner_text = test.protected.read_bytes().decode('utf-8')
    protected = {
        'kind': 'file',
        'ref': owner_entry['ref'],
        'locator': {'root': owner_entry['root'], 'relative': owner_entry['relative']},
        'role': 'protected',
        'required': True,
        'present': True,
        'identity': owner_entry['identity'],
        'hash': owner_entry['hash'],
        'projection': owner_text,
        'projection_hash': improvement_store._hash(owner_text),
    }
    return capture_semantics(
        surface={**surface, 'language': 'en'},
        sources=[protected],
        content=owner_text,
        complete_plan=True,
    )


def _procedure(cue, steps, *, applicability=(), exclusions=()):
    """An owner decision of kind 'procedure' that stays valid long after the test ends."""
    return {
        'kind': 'procedure',
        'cue': cue,
        'procedure': steps,
        'applicability': list(applicability),
        'exclusions': list(exclusions),
        'expires_at': time.time() + FAR_FUTURE,
    }


def _after_write(blobs, side_effect, *, once=False):
    """Wrap blobs.write so `side_effect(brain)` runs after every write, or only the first."""
    original_write = blobs.write
    triggered = False

    def write(brain, raw):
        nonlocal triggered
        digest = original_write(brain, raw)
        if not (once and triggered):
            triggered = True
            side_effect(brain)
        return digest

    return write


def _use_semantic_host(case):
    case.host.context_capture = lambda *args: semantic_capture(case.source, *args)
    from improvement_recipe_archive import RecipeArchive

    case.archive = RecipeArchive(case.plans)


class RecipeArchiveTests(unittest.TestCase):
    def setUp(self):
        archive_module = importlib.util.find_spec('improvement_recipe_archive')
        self.assertIsNotNone(archive_module, 'Actual encrypted canonical RecipeArchive is absent')
        self._build_fixture(semantic=True)
        _use_semantic_host(self)
        self.candidate = self.stage('one', 'Check every subtotal.')
        self.decision = _procedure(
            'When checking authorized totals',
            'Count each authorized row once, then check the subtotal.',
            applicability=['Tabular totals'],
            exclusions=['Missing required rows'],
        )

    def _build_fixture(self, *, semantic):
        """Run PreparationTests.setUp and copy over what the tests reach for."""
        with ExitStack() as stack:
            if semantic:
                stack.enter_context(
                    patch.object(
                        snapshot_cases.HostSnapshotTests, 'context_capture', semantic_capture
                    )
                )
            self.f = preparation_cases.PreparationTests()
            self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.source = self.f.f.f
        for name in ('owner', 'assets', 'store', 'plans', 'host'):
            setattr(self, name, getattr(self.f, name))

    def stage(self, suffix, instruction, *, evidence_refs=None):
        """Stage one candidate. Staging 'one' first declares the owner's editable region."""
        target = self.source.target
        skill_bytes = self.source.skill.read_bytes()
        region_start, region_end = skill_bytes.index(ANCHOR), len(skill_bytes)
        authoring = self.plans.authoring
        if suffix == 'one':
            authoring.declare_region(
                self.owner,
                PLAN_ID,
                target['revision_id'],
                region_start,
                region_end,
                expected_target_generation=1,
                event_key='archive-owner-region',
            )
        body_patch = {
            'version': 1,
            'target_id': target['target_id'],
            'base_revision_id': target['revision_id'],
            'before_hash': hashlib.sha256(skill_bytes).hexdigest(),
            'operation': 'replace_body_region',
            'start': region_start,
            'end': region_end,
            'replacement': f'Retain owner rules.\n{instruction}\n',
            'hypothesis': 'Count authorized rows.',
            'failure_signature': 'Omitted row.',
            'expected_behavior': 'Every row counted once.',
            'possible_regressions': ['Duplicate row.'],
            'evidence_refs': [] if evidence_refs is None else evidence_refs,
            'angle': 'execution',
        }
        return authoring.stage(self.owner, PLAN_ID, body_patch, event_key=f'archive-stage-{suffix}')

    def capture(self, *, key='archive-owner-capture', decision=None, **changes):
        candidate_id = changes.pop('candidate_id', self.candidate['candidate_id'])
        generation = changes.pop('expected_generation', 1)
        return self.archive.capture(
            self.owner,
            PLAN_ID,
            candidate_id,
            self.decision if decision is None else decision,
            expected_generation=generation,
            expected_context_generation=1,
            event_key=key,
            **changes,
        )

    def rows(self, table):
        with closing(self.store._conn()) as db:
            cursor = db.execute(f'SELECT * FROM {table} ORDER BY rowid')
            return [dict(row) for row in cursor]

    def assert_nothing_published(self):
        self.assertEqual(self.rows('improvement_recipes'), [])
        events = self.rows('improvement_events')
        self.assertFalse([row for row in events if row['operation'] == 'recipe_capture'])

    def assert_capture_refused(self, error, *patches, **capture_kwargs):
        """Under `patches`, capture must raise `error` and publish nothing at all."""
        with ExitStack() as stack:
            for active in patches:
                stack.enter_context(active)
            with self.assertRaises(error):
                self.capture(**capture_kwargs)
        self.assert_nothing_published()

    def read_manifest(self, saved):
        raw = self.assets.blobs.read(self.owner.brain_id, saved['manifest_hash'])
        return json.loads(raw)

    def revoke(self, event_key):
        self.host.revoke(self.owner, PLAN_ID, expected_generation=1, event_key=event_key)

    def test_actual_encrypted_manifest_uses_original_source_pins_and_unverified_grade(self):
        # Capturing must not touch these tables at all.
        unrelated = ('agent_calls', 'improvement_case_exposures', 'improvement_operations')
        before = {table: self.rows(table) for table in unrelated}
        result = self.capture()
        self.assertEqual(set(result), CAPTURE_RESULT_FIELDS)
        self.assertRegex(result['recipe_id'], '^ir_[0-9a-f]{24}$')

        recipe = self.read_manifest(result)
        self.assertEqual(set(recipe), MANIFEST_FIELDS)
        basis = recipe['source_basis']
        self.assertEqual(set(basis), SOURCE_BASIS_FIELDS)
        self.assertEqual(set(basis['candidate']), BASIS_CANDIDATE_FIELDS)
        self.assertEqual(set(basis['context']), BASIS_CONTEXT_FIELDS)
        self.assertEqual(recipe['verdict'], 'untested')
        self.assertEqual(recipe['confidence_basis'], UNTESTED_CONFIDENCE)
        self.assertEqual(recipe['authorship'], 'owner_unverified_procedure')
        self.assertEqual(recipe['source_basis_hash'], improvement_store._hash(basis))
        self.assertEqual(recipe['trial_refs'], [])
        self.assertIsNone(basis['preparation'])
        self.assertIsNone(recipe['comparison'])
        self.assertLessEqual(recipe['expires_at'], recipe['checked_at'] + THIRTY_DAYS)
        target_row = self.rows('improvement_targets')[0]
        self.assertEqual(recipe['target_protected_hash'], target_row['protected_hash'])
        self.assertNotEqual(recipe['owner_rule_hash'], recipe['target_protected_hash'])

        blob_file = self.assets.blobs._path(self.owner.brain_id, result['manifest_hash'])
        on_disk = blob_file.read_bytes()
        self.assertTrue(on_disk.startswith(b'enc:'))
        self.assertNotIn(self.decision['procedure'].encode(), on_disk)
        self.assertEqual({table: self.rows(table) for table in before}, before)
        self.assertEqual(self.rows('improvement_recipe_states')[0]['generation'], 1)

    def test_second_original_candidate_preserves_own_provenance(self):
        second_candidate = self.stage('two', 'Check each selected total twice.')
        result = self.capture(candidate_id=second_candidate['candidate_id'])
        ordinal = self.read_manifest(result)['source_basis']['candidate']['ordinal']
        self.assertEqual(ordinal, 2)

    def test_no_entry_records_only_actual_basis_and_replays_cold(self):
        no_entry = {'kind': 'NO_ENTRY'}
        result = self.capture(decision=no_entry)
        self.assertEqual(set(result), NO_ENTRY_RESULT_FIELDS)
        self.assertEqual(self.rows('improvement_recipes'), [])
        self.revoke('archive-revoke-source')
        # A replay is answered from the stored event: no decrypting, no fresh observation.
        no_decrypt = AssertionError('Replay cannot decrypt')
        no_refresh = AssertionError('Replay cannot refresh')
        with (
            patch.object(self.assets.blobs, 'read', side_effect=no_decrypt),
            patch.object(self.host, '_snapshot_observe', side_effect=no_refresh),
        ):
            self.assertEqual(self.capture(decision=dict(no_entry)), result)

    def test_changed_payload_conflicts_and_recorded_replay_is_cold_after_off(self):
        result = self.capture()
        self.source.protected.unlink()
        self.assets.set_policy(self.owner, 'off', expected_version=0, event_key='archive-mode-off')
        with patch.object(
            self.assets.blobs, 'read', side_effect=AssertionError('Replay cannot decrypt')
        ):
            self.assertEqual(self.capture(), result)
            with self.assertRaisesRegex(improvement_store.ConflictError, 'event_payload_conflict'):
                self.capture(decision={**self.decision, 'cue': 'Changed cue'})

    def test_closed_raw_text_and_expiry_validation_precedes_writes(self):
        invalid_edits = (
            {'procedure': ' '},
            {'cue': '\0bad'},
            {'procedure': '\ud800'},
            {'expires_at': True},
            {'expires_at': float('inf')},
            {'verdict': 'helped'},
            {'source_refs': []},
            {'procedure': 'Bearer abcdefghijklmnop1234567890'},
            {'applicability': ['x', 'x']},
            {'exclusions': ['']},
            {'cue': 'x' * 1001},
            {'procedure': 'x' * 16385},
        )
        for edit in invalid_edits:
            with self.subTest(change=repr(edit)):
                with self.assertRaises(ValueError):
                    self.capture(decision={**self.decision, **edit})
        self.assert_nothing_published()

    def test_source_drift_during_last_blob_write_refuses_all_rows_and_event(self):
        def owner_rewrites_rule(brain):
            self.source.protected.write_bytes(b'Changed protected owner rule.\n')

        blobs = self.assets.blobs
        self.assert_capture_refused(
            improvement_store.ConflictError,
            patch.object(blobs, 'write', side_effect=_after_write(blobs, owner_rewrites_rule)),
        )

    def test_no_entry_final_observation_cannot_publish_stale_decision(self):
        observe = self.host._snapshot_observe

        def drift_after_observing(*args):
            observe(*args)
            self.source.protected.write_bytes(b'Changed final source.\n')

        self.assert_capture_refused(
            improvement_store.ConflictError,
            patch.object(self.host, '_snapshot_observe', side_effect=drift_after_observing),
            decision={'kind': 'NO_ENTRY'},
        )

    def test_old_source_expiry_cannot_restart_at_copy_time(self):
        context_born = self.rows('improvement_trial_contexts')[-1]['created_at']
        one_second_late = context_born + THIRTY_DAYS + 1
        self.assert_capture_refused(
            PermissionError,
            patch('improvement_recipe_archive.time.time', return_value=one_second_late),
        )

    def test_engine_drift_revocation_foreign_and_unsupported_provider_refuse(self):
        from improvement_trial_file_sources import BrainFileFixtures

        # Wrapping the observer makes it something other than the supported provider class.
        observer = self.host.fixture_observer
        with patch.object(self.host, 'fixture_observer', wraps=observer):
            with self.assertRaises(PermissionError):
                self.capture()
        self.assertIs(type(self.host.fixture_observer), BrainFileFixtures)

        engine = self.source.engine
        engine['reasoning'] = 'high'
        with self.assertRaises(improvement_store.ConflictError):
            self.capture()
        engine['reasoning'] = 'medium'

        with self.assertRaises(PermissionError):
            self.archive.capture(
                self.source.other,
                PLAN_ID,
                self.candidate['candidate_id'],
                self.decision,
                expected_generation=1,
                expected_context_generation=1,
                event_key='foreign-archive-capture',
            )
        self.revoke('archive-source-revoked')
        self.assert_capture_refused(PermissionError)

    def test_generation_and_context_generation_cannot_be_caller_authority(self):
        with self.assertRaises(improvement_store.ConflictError):
            self.capture(expected_generation=2)
        with self.assertRaises((improvement_store.ConflictError, TypeError)):
            self.archive.capture(
                self.owner,
                PLAN_ID,
                self.candidate['candidate_id'],
                self.decision,
                expected_generation=1,
                expected_context_generation=2,
                event_key='archive-wrong-context',
            )
        self.assert_nothing_published()

    def test_concurrent_same_event_has_one_immutable_record(self):
        both_ready = threading.Barrier(2)

        def race(_):
            both_ready.wait(timeout=10)
            return self.capture()

        with ThreadPoolExecutor(max_workers=2) as workers:
            left, right = workers.map(race, range(2))
        self.assertEqual(left, right)
        self.assertEqual(len(self.rows('improvement_recipes')), 1)

    def test_unknown_capture_cannot_guess_empty_owner_rules(self):
        # Start again from the plain v1 context collector, which records no semantics.
        self.f.doCleanups()
        self._build_fixture(semantic=False)
        from improvement_recipe_archive import RecipeArchive

        self.archive = RecipeArchive(self.plans)
        self.candidate = self.stage('one', 'Check every subtotal.')
        refused = self.assertRaisesRegex(PermissionError, 'semantic_capture')
        with refused:
            self.capture()
        self.assert_nothing_published()

    def test_policy_off_during_slow_write_and_bad_readback_cannot_publish(self):
        def owner_turns_policy_off(brain):
            self.assets.set_policy(
                self.owner, 'off', expected_version=0, event_key='archive-off-during-write'
            )

        blobs = self.assets.blobs
        self.assert_capture_refused(
            PermissionError,
            patch.object(blobs, 'write', side_effect=_after_write(blobs, owner_turns_policy_off)),
        )

    def test_late_holdout_alias_cannot_relabel_tuning_source(self):
        def register_tuning_case_as_holdout(brain):
            with self.store._Tx(self.store) as tx:
                tuning_fingerprint = tx.execute(
                    "SELECT fingerprint FROM improvement_case_families WHERE case_id='case-0' LIMIT 1"
                ).fetchone()[0]
                holdout_row = (
                    self.f.association['case_set_id'],
                    'case-1',
                    brain,
                    tuning_fingerprint,
                    'qualification',
                )
                tx.execute('INSERT INTO improvement_case_families VALUES(?,?,?,?,?)', holdout_row)

        blobs = self.assets.blobs
        aliasing = _after_write(blobs, register_tuning_case_as_holdout)
        with patch.object(blobs, 'write', side_effect=aliasing):
            with self.assertRaisesRegex(PermissionError, 'holdout_alias'):
                self.capture()
        self.assert_nothing_published()

    def test_manifest_readback_and_upstream_marker_are_checked_before_publication(self):
        from improvement_harness2_context import GRADER_VERDICT_MARKERS

        # A procedure that smuggles in a grader verdict marker is rejected outright.
        marked = dict(self.decision, procedure=GRADER_VERDICT_MARKERS[0])
        with self.assertRaises(ValueError):
            self.capture(decision=marked)

        blobs = self.assets.blobs
        original_read, original_write = blobs.read, blobs.write
        digests_written = []

        def note_digest(brain, raw):
            digests_written.append(original_write(brain, raw))
            return digests_written[-1]

        def damage_newest_blob(brain, digest):
            payload = original_read(brain, digest)
            if digests_written and digest == digests_written[-1]:
                return payload + b' '
            return payload

        self.assert_capture_refused(
            AssetUnavailable,
            patch.object(blobs, 'write', side_effect=note_digest),
            patch.object(blobs, 'read', side_effect=damage_newest_blob),
        )


class RecipePreparationTests(unittest.IsolatedAsyncioTestCase):
    factory = improver_input_cases.ImproverInputTests.factory
    prepare = improver_input_cases.ImproverInputTests.prepare
    stage = RecipeArchiveTests.stage
    rows = RecipeArchiveTests.rows
    assert_nothing_published = RecipeArchiveTests.assert_nothing_published
    assert_capture_refused = RecipeArchiveTests.assert_capture_refused
    read_manifest = RecipeArchiveTests.read_manifest

    @classmethod
    def setUpClass(cls):
        import _improvement_history

        history = _improvement_history.load(
            'dbdec4eb', 'improvement_improver_inputs', '_archive_original_improver_inputs'
        )
        cls.original_inputs = history.ImproverInputs

    def setUp(self):
        # The fixture's setUp runs on this very async case. A second, manually driven
        # IsolatedAsyncioTestCase would have no runner left to execute its doCleanups.
        self.addCleanup(self.borrowed_source_was_closed)
        with patch.object(snapshot_cases.HostSnapshotTests, 'context_capture', semantic_capture):
            improver_input_cases.ImproverInputTests.setUp(self)
        self.source = self.f.f.f
        self.store = self.assets.store
        self.plans = self.f.plans
        _use_semantic_host(self)
        self.decision = _procedure('When checking authorized totals', 'Check each subtotal.')

    def borrowed_source_was_closed(self):
        source = self.source
        self.assertFalse(
            source.directory._finalizer.alive, 'Borrowed source directory was not explicitly closed'
        )
        self.assertFalse(source.root.exists(), 'Borrowed source scratch root remains after cleanup')

    async def prepared(self):
        """Prepare the plan, then stage the single candidate every archive test captures."""
        await self.prepare()
        self.candidate = self.stage('one', 'Check each authorized subtotal.')

    def capture(self, *, decision=None):
        chosen = self.decision if decision is None else decision
        return self.archive.capture(
            self.owner,
            PLAN_ID,
            self.candidate['candidate_id'],
            chosen,
            expected_generation=3,
            expected_context_generation=1,
            event_key='archive-sealed-preparation',
        )

    def first_sealed_ref(self):
        return self.sealed['result_refs'][0]

    async def test_exact_real_sealed_results_and_decoded_trace_are_normalized_without_private_text(
        self,
    ):
        await self.prepared()
        recipe = self.read_manifest(self.capture())
        self.assertEqual(recipe['source_basis']['preparation'], self.sealed)
        self.assertEqual(len(recipe['trial_refs']), 1)
        trial_ref = recipe['trial_refs'][0]
        sealed_ref = self.first_sealed_ref()
        self.assertEqual(
            {pin: trial_ref[pin] for pin in TRIAL_REF_PINS},
            {pin: sealed_ref[pin] for pin in TRIAL_REF_PINS},
        )
        ref_row = self.rows('improvement_recipe_trial_refs')[0]
        self.assertEqual(ref_row['trace_hash'], trial_ref['trace_hash'])
        self.assertEqual(ref_row['trace_count'], trial_ref['trace_count'])
        self.assertEqual(ref_row['position'], 0)
        # Neither the baseline text nor the owner's private answer may leak into the recipe.
        recipe_json = improvement_store._json(recipe)
        self.assertNotIn('synthetic preparation baseline', recipe_json)
        self.assertNotIn('private-owner-answer', recipe_json)
        self.assertEqual(recipe['verdict'], 'untested')

    async def test_preparation_exists_but_unsealed_is_not_absent(self):
        self.candidate = self.stage('one', 'Check every subtotal.')
        with self.assertRaises(improvement_store.ConflictError):
            self.archive.capture(
                self.owner,
                PLAN_ID,
                self.candidate['candidate_id'],
                self.decision,
                expected_generation=2,
                expected_context_generation=1,
                event_key='archive-unsealed-preparation',
            )
        self.assert_nothing_published()

    async def test_original_candidate_evidence_deduplicates_only_exact_sealed_pins(self):
        await self.prepared()
        evidence = [{'kind': 'tuning_trial', 'id': self.first_sealed_ref()['trial_id']}]
        self.candidate = self.stage(
            'two', 'Check the original sealed subtotal.', evidence_refs=copy.deepcopy(evidence)
        )
        recipe = self.read_manifest(self.capture())
        # The evidence points at the same sealed trial, so it is not listed a second time.
        self.assertEqual(len(recipe['trial_refs']), 1)
        self.assertEqual(recipe['source_basis']['candidate_evidence_refs'], evidence)

    async def test_shared_history_keeps_original_sealed_proposer_bytes_and_recipes_empty(self):
        await self.prepared()
        from_history = self.original_inputs(self.plans).build(
            self.owner, PLAN_ID, expected_generation=3
        )
        from_archive = self.archive.inputs.build(self.owner, PLAN_ID, expected_generation=3)
        self.assertEqual(from_archive, from_history)
        self.assertEqual(from_archive['data']['recipes'], [])
        stored = self.assets.blobs.read(self.owner.brain_id, from_archive['input_blob_hash'])
        self.assertEqual(stored, improvement_store._json(from_history['data']).encode('utf-8'))

    async def test_changed_original_result_pointer_during_blob_write_refuses(self):
        await self.prepared()
        trial_id = self.admitted.trial_id

        def reevaluate_trial(brain):
            current = self.trials.get(self.owner, trial_id)
            self.trials.reevaluate(
                self.owner,
                trial_id,
                1,
                expected_generation=current['generation'],
                event_key='archive-reevaluation-during-write',
                checker_registry={},
            )

        blobs = self.assets.blobs
        self.assert_capture_refused(
            improvement_store.ConflictError,
            patch.object(
                blobs, 'write', side_effect=_after_write(blobs, reevaluate_trial, once=True)
            ),
        )

    async def test_late_trace_during_blob_write_and_no_entry_final_guard_refuse(self):
        await self.prepared()
        late_exit = {
            'version': 1,
            'sequence': 999,
            'type': 'worker_error',
            'reason': 'late_exit',
            'error_type': 'RuntimeError',
        }

        def record_late_packet(brain):
            self.trials.append_observation(
                self.owner,
                self.admitted.trial_id,
                dict(late_exit),
                lease_token=self.original_writer,
                attempt=1,
                late=True,
            )

        blobs = self.assets.blobs
        self.assert_capture_refused(
            improvement_store.ConflictError,
            patch.object(
                blobs, 'write', side_effect=_after_write(blobs, record_late_packet, once=True)
            ),
        )


SYNTHETIC_TRACE_PACKET = {
    'version': 1,
    'sequence': 1,
    'type': 'worker_error',
    'reason': 'synthetic_storage_observation',
    'error_type': 'SyntheticFixture',
}


def traced_selection_cells(fixture, **kwargs):
    """Seed the selection cells, then attach one real encrypted trace packet to each result."""
    from improvement_trial_evidence import _packet

    _SEED_CELLS(fixture, **kwargs)
    brain = fixture.owner.brain_id
    blobs = fixture.assets.blobs
    with closing(fixture.store._conn()) as db:
        result_rows = db.execute(
            'SELECT r.* FROM improvement_trial_results r '
            'JOIN improvement_experiment_trial_links l ON l.trial_id=r.trial_id AND l.brain_id=r.brain_id '
            'WHERE l.comparison_id=? AND r.brain_id=?',
            (fixture.h.comparison['id'], brain),
        )
        seeded = [dict(row) for row in result_rows]

    # Write every blob first, then insert all rows in one transaction.
    staged = []
    for result_row in seeded:
        report = json.loads(blobs.read(brain, result_row['blob_hash']))
        _, encoded_packet = _packet(dict(SYNTHETIC_TRACE_PACKET))
        packet_hash = blobs.write(brain, encoded_packet)
        report['trace'] = {
            'count': 1,
            'last_sequence': 1,
            'hash': improvement_store._hash([[1, packet_hash]]),
        }
        report_hash = blobs.write(brain, improvement_store._json(report).encode())
        staged.append((result_row, packet_hash, report_hash))

    with fixture.store._Tx(fixture.store) as tx:
        for result_row, packet_hash, report_hash in staged:
            trial_id = result_row['trial_id']
            traced_id = f'{result_row["id"]}_traced'
            now = time.time()
            observation = (
                trial_id,
                brain,
                'worker_error',
                packet_hash,
                improvement_store._json([packet_hash]),
                now,
            )
            tx.execute(
                'INSERT INTO improvement_trial_observations VALUES(?,?,1,1,?,?,?,0,?)', observation
            )
            tx.execute(
                'INSERT INTO improvement_trial_results VALUES(?,?,?,?,?,?,?)',
                (traced_id, trial_id, brain, 1, report_hash, report_hash, now),
            )
            pointer = {'result_id': traced_id, 'result_hash': report_hash, 'blob_hash': report_hash}
            tx.execute(
                'UPDATE improvement_trial_attempts SET result_json=? WHERE trial_id=? AND brain_id=? AND attempt=1',
                (improvement_store._json(pointer), trial_id, brain),
            )


class RecipeComparisonTests(unittest.TestCase):
    rows = RecipeArchiveTests.rows
    assert_nothing_published = RecipeArchiveTests.assert_nothing_published
    assert_capture_refused = RecipeArchiveTests.assert_capture_refused
    read_manifest = RecipeArchiveTests.read_manifest

    def setUp(self):
        class SelectionWithTraces(selection_cases.ExperimentSelectionTests):
            seed_technical_complete_cells = traced_selection_cells

        with patch.object(snapshot_cases.HostSnapshotTests, 'context_capture', semantic_capture):
            self.fixture = SelectionWithTraces()
            self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        selection = self.fixture
        self.owner = selection.owner
        self.assets = selection.assets
        self.store = selection.store
        self.plans = selection.h.h.plans()
        self.host = self.plans.host
        self.source = selection.h.h.f
        _use_semantic_host(self)
        self.candidate = selection.h.h.h.candidate
        self.decision = _procedure('When checking totals', 'Check all authorized subtotals.')
        self.generation = selection.saved['generation']

    def capture(self):
        return self.archive.capture(
            self.owner,
            PLAN_ID,
            self.candidate['candidate_id'],
            self.decision,
            expected_generation=self.generation,
            expected_context_generation=1,
            event_key='archive-observed-procedure',
        )

    def test_selection_win_never_certifies_transferable_procedure_as_helped(self):
        self.generation = self.fixture.select()['generation']
        recipe = self.read_manifest(self.capture())
        # Winning the selection is evidence, but the procedure is still only 'confounded'.
        self.assertEqual(recipe['verdict'], 'confounded')
        self.assertTrue(recipe['comparison']['summary']['selection_supported'])
        confidence = recipe['confidence_basis']
        self.assertEqual(confidence['candidate_outcome'], 'eligible')
        self.assertFalse(confidence['business_proof'])
        self.assertEqual(len(recipe['trial_refs']), 2)
        self.assertEqual(len(self.rows('improvement_recipe_trial_refs')), 2)

    def test_latest_incomplete_publication_cannot_fall_back_to_old_favorable_report(self):
        self.generation = self.fixture.incomplete_then_restore()['generation']
        self.assert_capture_refused(
            (PermissionError, improvement_store.ConflictError, AssetUnavailable)
        )

    def test_new_report_during_slow_manifest_write_is_fenced(self):
        def publish_a_newer_report(brain):
            self.fixture.reports.create(
                self.owner,
                self.fixture.h.comparison['id'],
                expected_generation=self.generation,
                event_key='archive-later-report',
            )

        blobs = self.assets.blobs
        self.assert_capture_refused(
            improvement_store.ConflictError,
            patch.object(
                blobs, 'write', side_effect=_after_write(blobs, publish_a_newer_report, once=True)
            ),
        )


if __name__ == '__main__':
    unittest.main()
