"""RecipeSources: the retained source authority of a trial context, kept exactly.

A real newer revision may be observed as "current", yet anything that already ran stays pinned
to its original binding. A late edit, a revoke, a schema change or a swapped dependency must all
be refused. Everything here is synthetic; no model provider is contacted.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import importlib.util
import json
import os
import sys
import unittest
from contextlib import ExitStack, closing, contextmanager
from unittest.mock import patch

import improvement_store
import test_improvement_trial_service as service_cases
from improvement_assets import capture_source
from improvement_blobs import AssetUnavailable
from improvement_trial_records import HostContextRecords
from resonance_store import Principal

SKILL_FILE = 'skills/custom/SKILL.md'
SNAPSHOT_FIELDS = {
    'version',
    'context_id',
    'context_generation',
    'binding_hash',
    'source_scope_hash',
    'engine_config_hash',
    'language',
    'owner_rule_hash',
    'binding',
    'current_capture',
    'current_targets',
    'target_authorities',
    'fixture_inventory',
    'sql',
    'authority_hash',
}
OWNER_RULE_KEYS = ('kind', 'ref', 'locator', 'required', 'present', 'hash', 'projection_hash')
# target_observer is called once ahead of the binding I/O and once per fresh pass, which makes
# its third return the final one before the snapshot is published.
LAST_TARGET_PASS = 3


@contextmanager
def after_return(callback, action, *, occurrence=1):
    """Call `action` the moment `callback` returns for the `occurrence`-th time.

    A profile hook is used so the real scratch authority can be changed after slow I/O while
    the object that owns it stays exactly the same one.
    """
    previous_hook = sys.getprofile()
    target_code = callback.__code__
    seen = 0

    def hook(frame, event, arg):
        nonlocal seen
        if event == 'return' and frame.f_code is target_code:
            seen += 1
            if seen == occurrence:
                action()
        if previous_hook is not None:
            previous_hook(frame, event, arg)

    sys.setprofile(hook)
    try:
        yield
    finally:
        sys.setprofile(previous_hook)


def _without_hash(snapshot):
    unsigned = dict(snapshot)
    unsigned.pop('authority_hash', None)
    return unsigned


def _unavailable():
    """RecipeSourceUnavailable, imported late so a missing module fails in the test itself."""
    from improvement_recipe_sources import RecipeSourceUnavailable

    return RecipeSourceUnavailable


class RecipeSourceTests(unittest.TestCase):
    def setUp(self):
        service = service_cases.DashboardServiceTests()
        service.setUp()
        self.f = service
        self.addCleanup(service.doCleanups)
        self.owner = service.f.owner
        self.host = service.factory(source_selections=service.selections)
        self.meta = service.create(self.host)
        brain = improvement_store._brain(self.owner)
        with closing(service.assets.store._conn()) as db:
            stored_context = self.host._row(db, brain, self.meta['experiment_id'])
            self.binding = self.host._decode(stored_context)

    def observer(self):
        found = importlib.util.find_spec('improvement_recipe_sources')
        self.assertIsNotNone(
            found, 'Concrete RecipeSources observer is missing after legitimate revision'
        )
        from improvement_recipe_sources import RecipeSources

        return RecipeSources(self.host)

    def capture(self, observer=None, **kwargs):
        sources = self.observer() if observer is None else observer
        return sources.capture(
            self.owner,
            self.meta['context_id'],
            expected_generation=kwargs.get('expected_generation', self.meta['generation']),
        )

    def assert_capture_raises(self, error, sources, *hooks):
        """Inside every context in `hooks`, capturing with `sources` must raise `error`."""
        with ExitStack() as stack:
            for hook in hooks:
                stack.enter_context(hook)
            with self.assertRaises(error):
                self.capture(sources)

    def revise(self):
        """Edit the target skill as the owner would, then capture that new revision."""
        brain = self.f.f.brain
        skill_file = brain / SKILL_FILE
        body = skill_file.read_bytes()
        skill_file.write_bytes(
            body.replace(b'PRIVATE MUTABLE TARGET BODY', b'REVISED MUTABLE TARGET BODY')
        )
        source, raw = capture_source(
            brain, 'skill', 'custom', pack_state_dir=self.f.f.state / 'packs-state'
        )
        revision = self.f.assets.capture(
            self.owner,
            source,
            raw,
            expected_generation=self.f.target['generation'],
            event_key='recipe-source-revision',
        )
        # Refresh the warmed mirror signature so it also sees the edited skill inventory.
        mirror = self.f.host.system_sync
        mirror._MIRROR_SIG[str(brain)] = mirror._mirror_signature(brain / 'skills')
        return revision

    def sql_write(self, statement, arguments=()):
        with closing(self.f.assets.store._conn()) as db:
            db.execute(statement, arguments)
            db.commit()

    def revoke(self):
        self.host.revoke(
            self.owner,
            self.meta['experiment_id'],
            expected_generation=self.meta['generation'],
            event_key='recipe-source-revoke',
        )

    def binding_left_unread(self):
        """Fail the test if anything decrypts a blob while this context is active."""
        return after_return(self.host.blobs.read, lambda: self.fail('binding must remain unread'))

    def bump_schema_past_current(self):
        next_version = improvement_store.SCHEMA_VERSION + 1
        self.sql_write('UPDATE improvement_schema SET version=? WHERE id=1', (next_version,))

    def retire_target(self, event_key):
        target = self.f.target
        self.f.assets.retire(
            self.owner,
            target['target_id'],
            expected_generation=target['generation'],
            event_key=event_key,
        )

    def rewrite_owner_rule(self, text):
        self.f.f.write(self.f.f.state, 'user_profile.md', text)

    def skill_lock(self):
        """A callable that clears the skill's write bits; the original mode is restored later."""
        skill_file = self.f.f.brain / SKILL_FILE
        mode = skill_file.stat().st_mode
        self.addCleanup(skill_file.chmod, mode)
        return lambda: skill_file.chmod(mode & ~0o222)

    def make_suggest_again(self):
        self.f.assets.set_policy(
            self.owner, 'suggest', expected_version=1, event_key='source-suggest'
        )

    def turn_policy_off(self):
        self.f.assets.set_policy(self.owner, 'off', expected_version=0, event_key='source-off')

    def test_legitimate_current_revision_is_observed_while_execution_stays_exact(self):
        revision = self.revise()
        self.assertEqual(revision['target_id'], self.f.target['target_id'])
        self.assertGreater(revision['generation'], self.f.target['generation'])
        # The old binding no longer matches what is on disk...
        with self.assertRaises(improvement_store.ConflictError):
            self.host._snapshot_observe(self.owner, self.binding)
        # ...but the recipe snapshot reports the new revision as current, binding untouched.
        sources = self.observer()
        snapshot = self.capture(sources)
        self.assertEqual(snapshot['binding'], self.binding)
        self.assertEqual(snapshot['current_targets'][0]['source_hash'], revision['source_hash'])
        self.assertNotEqual(snapshot['current_capture'], self.binding['capture'])
        self.assertEqual(snapshot['fixture_inventory'], self.binding['fixture_inventory'])
        sources.check(self.owner, snapshot)

    def test_snapshot_is_exact_private_and_read_only(self):
        sources = self.observer()
        store = self.f.assets.store
        scratch_root = self.f.f.root

        def file_listing():
            return sorted(str(path) for path in scratch_root.rglob('*'))

        with closing(store._conn()) as db:
            database_before = list(db.iterdump())
        files_before = file_listing()
        snapshot = self.capture(sources)
        self.assertEqual(set(snapshot), SNAPSHOT_FIELDS)
        self.assertEqual(set(snapshot['sql']), {'context', 'grant', 'policy', 'targets'})
        self.assertEqual(
            snapshot['authority_hash'], improvement_store._hash(_without_hash(snapshot))
        )
        sources.check(self.owner, snapshot)
        self.assertEqual(files_before, file_listing())
        with closing(store._conn()) as db:
            self.assertEqual(database_before, list(db.iterdump()))
            self.assertEqual(db.execute('SELECT count(*) FROM agent_calls').fetchone()[0], 0)
        # Editing a field is caught, and so is editing it and re-signing the hash.
        edited = copy.deepcopy(snapshot)
        edited['language'] = 'en'
        with self.assertRaises(improvement_store.ConflictError):
            sources.check(self.owner, edited)
        edited['authority_hash'] = improvement_store._hash(_without_hash(edited))
        with self.assertRaises(improvement_store.ConflictError):
            sources.check(self.owner, edited)

    def test_unrelated_current_discovery_is_fresh_and_old_execution_stays_exact(self):
        sources = self.observer()
        first = self.capture(sources)
        helper_agent = (
            '---\nname: New helper\nrole: Fresh discovery metadata\n---\nPRIVATE AGENT BODY\n'
        )
        self.f.f.write(self.f.f.brain, 'agents/new-helper.md', helper_agent)
        second = self.capture(sources)
        self.assertNotEqual(second['current_capture'], first['current_capture'])
        self.assertEqual(second['binding'], self.binding)
        self.assertEqual(second['owner_rule_hash'], first['owner_rule_hash'])
        # Only the agent's metadata is discovered; its private body never enters the context.
        self.assertIn('New helper', str(second['current_capture']))
        context_text = second['current_capture']['baseline_context']['content']
        self.assertNotIn('PRIVATE AGENT BODY', context_text)
        sources.check(self.owner, second)
        with self.assertRaises(improvement_store.ConflictError):
            sources.check(self.owner, first)
        with self.assertRaises(ValueError):
            self.host._snapshot_observe(self.owner, self.binding)

    def test_current_suggest_policy_can_advance_without_authorizing_old_execution(self):
        self.turn_policy_off()
        self.make_suggest_again()
        observed = self.capture()
        # The live policy moved on to version 2; the old binding still carries version 0.
        self.assertEqual(observed['sql']['policy']['version'], 2)
        self.assertEqual(observed['binding']['grant']['policy_version'], 0)
        with closing(self.f.assets.store._conn()) as db:
            with self.assertRaises(improvement_store.ConflictError):
                self.host._snapshot_binding(db, self.owner, self.meta['experiment_id'], self.f.ref)

    def test_foreign_owner_brain_and_stale_generation_refuse_before_binding_reads(self):
        sources = self.observer()
        outsiders = (
            Principal('agent', 'agent-1', str(self.f.f.brain)),
            Principal('owner', 'owner-2', str(self.f.f.root / 'foreign')),
        )
        current_generation = self.meta['generation']
        with self.binding_left_unread():
            for outsider in outsiders:
                with self.subTest(owner=outsider):
                    with self.assertRaises(PermissionError):
                        sources.capture(
                            outsider,
                            self.meta['context_id'],
                            expected_generation=current_generation,
                        )
            with self.assertRaises(improvement_store.ConflictError):
                self.capture(sources, expected_generation=current_generation + 1)

    def test_source_grant_revocation_and_policy_off_refuse_before_binding_reads(self):
        unavailable = _unavailable()
        sources = self.observer()
        self.turn_policy_off()
        self.assert_capture_raises(unavailable, sources, self.binding_left_unread())
        self.make_suggest_again()
        self.revoke()
        with self.binding_left_unread():
            with self.assertRaises(improvement_store.ConflictError):
                self.capture(sources)
            with self.assertRaises(unavailable):
                self.capture(sources, expected_generation=self.meta['generation'] + 1)

    def test_future_schema_refuses_before_binding_reads(self):
        sources = self.observer()
        self.bump_schema_past_current()
        self.assert_capture_raises(
            improvement_store.SchemaError, sources, self.binding_left_unread()
        )

    def test_malformed_current_schema_refuses_before_binding_reads(self):
        sources = self.observer()
        self.sql_write('DROP TRIGGER improvement_recipe_states_delete')
        self.assert_capture_raises(
            improvement_store.ConflictError, sources, self.binding_left_unread()
        )

    def test_sql_target_retirement_refuses_before_binding_reads(self):
        unavailable = _unavailable()
        sources = self.observer()
        self.retire_target('recipe-source-retire')
        self.assert_capture_raises(unavailable, sources, self.binding_left_unread())

    def test_late_protected_edit_after_binding_read_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        edit_rule = after_return(
            HostContextRecords._decode,
            lambda: self.rewrite_owner_rule('Changed actual owner rule.'),
        )
        self.assert_capture_raises(unavailable, sources, edit_rule)

    def test_late_fixture_edit_after_current_capture_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        recipe_capture = self.host.context_capture._collector.recipe_capture

        def overwrite_fixture():
            self.f.input.write_bytes(b'{"input":"changed fixture"}')

        self.assert_capture_raises(
            unavailable, sources, after_return(recipe_capture, overwrite_fixture)
        )

    def test_late_protected_edit_after_fixture_read_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        read_fixture = type(self.host.fixture_observer).__call__
        edit_rule = after_return(
            read_fixture, lambda: self.rewrite_owner_rule('Late actual owner rule.')
        )
        self.assert_capture_raises(unavailable, sources, edit_rule)

    def test_late_selected_engine_edit_after_fixture_read_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        read_fixture = type(self.host.fixture_observer).__call__

        def owner_picks_opus():
            self.f.f.settings['model']['main']['model'] = 'opus'
            self.f.f.save_settings()

        self.assert_capture_raises(
            unavailable, sources, after_return(read_fixture, owner_picks_opus)
        )

    def test_final_sql_source_grant_fence_follows_last_target_callback(self):
        sources = self.observer()
        late_revoke = after_return(
            self.host.target_observer, self.revoke, occurrence=LAST_TARGET_PASS
        )
        self.assert_capture_raises(improvement_store.ConflictError, sources, late_revoke)

    def test_final_sql_target_fence_follows_last_target_callback(self):
        unavailable = _unavailable()
        sources = self.observer()
        late_retire = after_return(
            self.host.target_observer,
            lambda: self.retire_target('late-source-retire'),
            occurrence=LAST_TARGET_PASS,
        )
        self.assert_capture_raises(unavailable, sources, late_retire)

    def test_final_schema_fence_follows_last_target_callback(self):
        sources = self.observer()
        late_schema = after_return(
            self.host.target_observer, self.bump_schema_past_current, occurrence=LAST_TARGET_PASS
        )
        self.assert_capture_raises(improvement_store.SchemaError, sources, late_schema)

    def test_actual_target_body_change_without_current_revision_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        skill_file = self.f.f.brain / SKILL_FILE
        skill_file.write_bytes(skill_file.read_bytes() + b'\nUncaptured source change.\n')
        self.assert_capture_raises(unavailable, sources)

    def test_actual_fixture_file_mode_change_revokes_original_inventory(self):
        unavailable = _unavailable()
        sources = self.observer()
        fixture_file = self.f.input
        mode = fixture_file.stat().st_mode
        self.addCleanup(fixture_file.chmod, mode)
        fixture_file.chmod(mode & ~0o222)
        self.assert_capture_raises(unavailable, sources)

    @unittest.skipIf(
        os.name == 'nt', 'Windows directory chmod does not exercise directory permissions'
    )
    def test_actual_root_mode_change_revokes_original_authority(self):
        unavailable = _unavailable()
        sources = self.observer()
        brain = self.f.f.brain
        mode = brain.stat().st_mode
        self.addCleanup(brain.chmod, mode)
        brain.chmod(mode ^ 0o020)
        self.assert_capture_raises(unavailable, sources)

    def test_protected_file_replacement_with_same_text_revokes_authority(self):
        unavailable = _unavailable()
        sources = self.observer()
        rule_file = self.f.f.state / 'user_profile.md'
        copy_file = rule_file.with_name('replacement.md')
        copy_file.write_bytes(rule_file.read_bytes())
        # The bytes are identical, but the file is a different one now.
        copy_file.replace(rule_file)
        self.assert_capture_raises(unavailable, sources)

    def test_retained_dependencies_drift_remains_integrity_error(self):
        unavailable = _unavailable()
        sources = self.observer()
        context_capture = self.host.context_capture
        replacements = (
            (self.host, 'selected_engine', lambda: self.binding['engine_config']),
            (self.host, 'target_observer', lambda *args: self.binding['targets']),
            (context_capture, '_check', lambda: None),
            (context_capture, '_collector', object()),
            (context_capture._collector, '_scan', lambda *args: None),
            (
                self.host,
                'fixture_observer',
                lambda *args, **kwargs: self.binding['fixture_inventory'],
            ),
        )
        # A swapped dependency is tampering, so it must not be reported as merely unavailable.
        for owner_object, attribute, stand_in in replacements:
            with self.subTest(name=attribute):
                with patch.object(owner_object, attribute, stand_in):
                    with self.assertRaises(improvement_store.ConflictError) as raised:
                        self.capture(sources)
                    self.assertNotIsInstance(raised.exception, unavailable)
        with patch.object(self.f.host.sessions, '_store', None):
            with self.assertRaisesRegex(ValueError, 'trial_service_source_lifetime_changed'):
                self.capture(sources)

    def test_retained_replacement_during_binding_read_remains_integrity_error(self):
        sources = self.observer()

        def disable_check():
            setattr(self.host.context_capture, '_check', lambda: None)

        self.assert_capture_raises(
            improvement_store.ConflictError,
            sources,
            after_return(HostContextRecords._decode, disable_check),
        )

    def test_corrupt_historical_ciphertext_is_integrity_error(self):
        from cryptography.fernet import InvalidToken

        unavailable = _unavailable()
        sources = self.observer()
        brain = improvement_store._brain(self.owner)
        with closing(self.f.assets.store._conn()) as db:
            stored_context = self.host._row(db, brain, self.meta['experiment_id'])
            first_blob_hash = json.loads(stored_context['blob_hashes_json'])[0]
        self.host.blobs._path(brain, first_blob_hash).write_bytes(b'enc:invalid-ciphertext')
        with self.assertRaises((AssetUnavailable, InvalidToken)) as raised:
            self.capture(sources)
        self.assertNotIsInstance(raised.exception, unavailable)

    def test_actual_source_module_replacement_is_integrity_error(self):
        sources = self.observer()
        fake_module = patch.dict(sys.modules, {'improvement_trial_dashboard': object()})
        self.assert_capture_raises(improvement_store.ConflictError, sources, fake_module)

    def test_sql_only_state_uses_current_revision_and_never_reads_sources(self):
        self.revise()
        sources = self.observer()
        must_not_decrypt = after_return(
            self.host.blobs.read, lambda: self.fail('SQL state cannot decrypt')
        )
        with must_not_decrypt, closing(self.f.assets.store._conn()) as db:
            state = sources._state(db, self.owner, self.meta['context_id'], self.meta['generation'])
        self.assertEqual(state['targets'][0]['generation'], 2)
        # The context row still pins the generation the trial ran with.
        bound_generations = improvement_store._json({self.f.target['target_id']: 1})
        self.assertEqual(state['context']['target_generations_json'], bound_generations)

    def host_store(self, **overrides):
        """A HostContextStore wired like self.host, with some providers replaced."""
        from improvement_trial_host import HostContextStore

        providers = {
            'context_capture': self.host.context_capture,
            'selected_engine': self.host.selected_engine,
            'target_observer': self.host.target_observer,
            'fixture_observer': self.host.fixture_observer,
            **overrides,
        }
        return HostContextStore(self.f.assets, **providers)

    def test_unsupported_host_is_refused_without_any_source_io(self):
        from improvement_recipe_sources import RecipeSources

        with self.assertRaises(TypeError):
            RecipeSources(object())
        replaying_host = self.host_store(
            context_capture=lambda *args: self.binding['capture'],
            selected_engine=lambda: self.binding['engine_config'],
            target_observer=lambda *args: self.binding['targets'],
        )
        with self.assertRaises(TypeError):
            RecipeSources(replaying_host)

    def test_borrowed_collector_cannot_legitimize_caller_engine_or_target_provider(self):
        from improvement_recipe_sources import RecipeSources

        caller_supplied_engine = self.host_store(
            selected_engine=lambda: self.binding['engine_config']
        )
        with self.assertRaises(TypeError):
            RecipeSources(caller_supplied_engine)
        caller_supplied_targets = self.host_store(
            target_observer=lambda *args: self.binding['targets']
        )
        with self.assertRaises(TypeError):
            RecipeSources(caller_supplied_targets)

    def test_actual_current_target_permissions_are_pinned_in_private_snapshot(self):
        from improvement_trial_file_sources import _authority

        sources = self.observer()
        while_writable = self.capture(sources)
        lock = self.skill_lock()
        lock()
        while_locked = self.capture(sources)
        self.assertTrue(
            'target_authorities' in while_writable,
            'Current target native authority must be retained',
        )
        self.assertNotEqual(
            while_writable['target_authorities'], while_locked['target_authorities']
        )
        locked_authority = {
            'target_id': self.f.target['target_id'],
            'authority': _authority(self.f.f.brain, SKILL_FILE),
        }
        self.assertEqual(while_locked['target_authorities'], [locked_authority])
        with self.assertRaises(improvement_store.ConflictError):
            sources.check(self.owner, while_writable)

    def test_actual_target_mode_change_during_target_callback_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        lock = self.skill_lock()
        self.assert_capture_raises(
            unavailable, sources, after_return(self.host.target_observer, lock)
        )

    def test_dashboard_recipe_capture_rejects_forged_volatile_locator(self):
        from improvement_trial_semantics import capture_semantics

        forged = copy.deepcopy(self.binding['capture'])
        volatile_entry = next(
            entry for entry in forged['sources'] if entry['ref'] == 'dashboard:volatile'
        )
        # Claim a caller-controlled clock as the locator, then reseal it so the hash matches.
        volatile_entry['locator'] = {'policy': 'caller-current-clock'}
        resealed = capture_semantics(
            surface=forged['surface'],
            sources=forged['sources'],
            content=forged['baseline_context']['content'],
            complete_plan=True,
        )
        with self.assertRaises(ValueError):
            self.host.context_capture.recipe_capture(
                self.owner, resealed['surface'], self.binding['targets'], frozen_capture=resealed
            )

    def test_actual_target_permissions_changed_after_binding_read_are_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        lock = self.skill_lock()
        self.assert_capture_raises(
            unavailable, sources, after_return(HostContextRecords._decode, lock)
        )

    def test_actual_target_permission_change_after_last_engine_read_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        lock = self.skill_lock()
        self.assert_capture_raises(
            unavailable, sources, after_return(self.host.selected_engine, lock, occurrence=3)
        )

    def test_actual_target_parent_replacement_during_callback_is_unavailable(self):
        unavailable = _unavailable()
        sources = self.observer()
        skill_dir = self.f.f.brain / 'skills/custom'
        parked = skill_dir.with_name('old-custom')
        self.assertTrue(skill_dir.resolve().is_relative_to(self.f.f.root.resolve()))

        def rebuild_parent():
            # Move the very same SKILL.md into a freshly created directory of the same name.
            skill_dir.rename(parked)
            skill_dir.mkdir()
            (parked / 'SKILL.md').rename(skill_dir / 'SKILL.md')
            parked.rmdir()

        self.assert_capture_raises(
            unavailable, sources, after_return(self.host.target_observer, rebuild_parent)
        )

    def test_injected_target_acl_projection_drift_is_unavailable(self):
        import improvement_trial_file_sources as file_sources

        unavailable = _unavailable()
        sources = self.observer()
        original_acl_hash = file_sources._acl_hash
        skill_file = self.f.f.brain / SKILL_FILE
        engine_read_done = []

        def acl_hash(path):
            if engine_read_done and path == skill_file:
                return 'e' * 64
            return original_acl_hash(path)

        # This injects a fault into the ACL projection check; no real native ACL is edited.
        self.assert_capture_raises(
            unavailable,
            sources,
            patch.object(file_sources, '_acl_hash', acl_hash),
            after_return(
                self.host.selected_engine, lambda: engine_read_done.append(True), occurrence=3
            ),
        )

    def test_same_brain_different_actor_is_rejected_by_authenticated_binding(self):
        unavailable = _unavailable()
        sources = self.observer()
        decode_calls = []
        same_brain_new_actor = Principal('owner', 'other-owner', str(self.f.f.brain))
        with after_return(HostContextRecords._decode, lambda: decode_calls.append(True)):
            with self.assertRaises(AssetUnavailable) as raised:
                sources.capture(
                    same_brain_new_actor,
                    self.meta['context_id'],
                    expected_generation=self.meta['generation'],
                )
        # The binding was decode_calls exactly once and then failed authentication.
        self.assertEqual(decode_calls, [True])
        self.assertNotIsInstance(raised.exception, unavailable)

    def test_retained_goal_store_connection_callback_drift_is_integrity_error(self):
        sources = self.observer()
        store = self.f.assets.store
        original_conn = store._conn

        def proxied_conn():
            return original_conn()

        self.assert_capture_raises(
            improvement_store.ConflictError, sources, patch.object(store, '_conn', proxied_conn)
        )

    def test_owner_rule_hash_validates_complete_v2_and_preserves_archive_order(self):
        from improvement_recipe_sources import owner_rule_hash

        bound_capture = self.binding['capture']
        protected = [entry for entry in bound_capture['sources'] if entry['role'] == 'protected']
        projected = [{key: entry[key] for key in OWNER_RULE_KEYS} for entry in protected]
        self.assertEqual(owner_rule_hash(bound_capture), improvement_store._hash(projected))
        unknown_coverage = copy.deepcopy(bound_capture)
        unknown_coverage['baseline_context']['coverage'] = 'unknown'
        with self.assertRaises(PermissionError):
            owner_rule_hash(unknown_coverage)
        old_version = copy.deepcopy(bound_capture)
        old_version['version'] = 1
        with self.assertRaises(ValueError):
            owner_rule_hash(old_version)


if __name__ == '__main__':
    unittest.main()
