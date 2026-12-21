"""The host-side QualificationSession and its private M0 scope; no native child is started.

Only two seams are patched: what release is observed and which runtime identity is reported.
The store, blobs, private root and child environments all run the real owner code.

QualificationSessionTests doubles as a fixture: the records and operation-binding suites call its
setUp() and open() to get a live Session.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import importlib
import importlib.util
import json
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import improvement_native_qualifications as qualifications
import test_improvement_native_sdk as sdk_cases

ENDPOINT = 'http://127.0.0.1:15432'
FINGERPRINT = 'a' * 64
REVIEW = 'b' * 64
SESSION_EVENT = "SELECT * FROM improvement_events WHERE operation='native_qualification_session'"
SESSION_BLOB_REF = (
    "SELECT result_json FROM improvement_events WHERE operation='native_qualification_session'"
)
IDENTITY_FIELDS = ('cli_version', 'cli_hash', 'sdk_version', 'profile_version', 'profile_hash')


def reviewed_candidates(prefix, review=REVIEW):
    """Patch the reviewed-candidate table to hold just this runtime (or nothing, if review=None)."""
    table = {(*prefix, FINGERPRINT): review} if review else {}
    return patch.object(qualifications, 'REVIEWED_QUALIFICATION_CANDIDATES', table, create=True)


class QualificationSessionTests(unittest.TestCase):
    def setUp(self):
        module_spec = importlib.util.find_spec('improvement_qualification_session')
        self.assertIsNotNone(module_spec, 'concrete host QualificationSession missing')
        self.m = importlib.import_module(module_spec.name)
        engine_pin = sdk_cases.pin()
        engine_pin['profile_version'] = 'claude-owned-images-v3'
        self.pin = engine_pin
        self.runtime = {
            'platform': sys.platform,
            'cli_hash': engine_pin['cli_hash'],
            'sdk_version': engine_pin['sdk_version'],
            'profile_hash': engine_pin['profile_hash'],
            'managed_policy': 'absent',
        }
        self.prefix = (sys.platform,) + tuple(engine_pin[field] for field in IDENTITY_FIELDS)
        self.fingerprint = FINGERPRINT
        self.review_hash = REVIEW
        self.endpoint = ENDPOINT

    def options(self, **changes):
        return {
            'pin': self.pin,
            'endpoint': self.endpoint,
            'expected_fingerprint': self.fingerprint,
            'lifetime_seconds': 300,
            'maximum_queries': 4,
            **changes,
        }

    def blocked_scratch(self, reason):
        """Make any attempt to allocate a scratch directory fail the test with `reason`."""
        return patch.object(
            self.m.tempfile, 'TemporaryDirectory', side_effect=AssertionError(reason)
        )

    def same_runtime(self, runtime=None):
        reported = copy.deepcopy(self.runtime) if runtime is None else runtime
        return patch.object(self.m, '_runtime_identity', return_value=reported)

    def open(self, **changes):
        observed = {
            'version': 1,
            'fingerprint': self.fingerprint,
            'manifests': {'engineering': 'not launch authority'},
        }
        with (
            reviewed_candidates(self.prefix),
            self.same_runtime(),
            patch.object(self.m, 'observe_release', return_value=observed),
        ):
            session = self.m.QualificationSession.open(**self.options(**changes))
        self.addCleanup(session.cleanup)
        return session

    def workspace(self, session, *parts, nested=False):
        folder = session.root.joinpath(*parts)
        folder.mkdir(parents=nested)
        return folder

    def assert_open_refused(self):
        with self.assertRaises(PermissionError):
            self.m.QualificationSession.open(**self.options())

    def test_no_reviewed_candidate_refuses_before_inventory_or_scratch_allocation(self):
        with (
            reviewed_candidates(self.prefix, review=None),
            patch.object(
                self.m, 'observe_release', side_effect=AssertionError('unreviewed inventory')
            ),
            self.blocked_scratch('unreviewed scratch'),
        ):
            with self.assertRaisesRegex(PermissionError, 'qualification_candidate_unreviewed'):
                self.m.QualificationSession.open(**self.options())

    def test_runtime_or_source_drift_refuses_before_scratch_allocation(self):
        runtime_drifts = {
            'cli_hash': 'f' * 64,
            'sdk_version': 'foreign',
            'profile_hash': 'f' * 64,
            'managed_policy': 'present',
        }
        for field, foreign_value in runtime_drifts.items():
            with (
                self.subTest(field=field),
                reviewed_candidates(self.prefix),
                self.same_runtime({**self.runtime, field: foreign_value}),
                self.blocked_scratch('drift scratch'),
            ):
                self.assert_open_refused()
        # Runtime matches, yet the release that is observed is not the reviewed one.
        with (
            reviewed_candidates(self.prefix),
            self.same_runtime(self.runtime),
            patch.object(self.m, 'observe_release', return_value={'fingerprint': 'f' * 64}),
            self.blocked_scratch('drift scratch'),
        ):
            self.assert_open_refused()

    def test_actual_fresh_private_root_records_encrypted_m0_scope_before_any_call(self):
        session = self.open()
        scope = session.scope()
        self.assertEqual(scope['domain'], 'qualification')
        self.assertIs(scope['account_ready'], False)
        pinned = {
            'pin_hash': self.m.IM._hash(self.pin),
            'release_fingerprint': self.fingerprint,
            'review_hash': self.review_hash,
        }
        for field, value in pinned.items():
            self.assertEqual(scope[field], value)
        self.assertEqual(scope['maximum_queries'], 4)
        self.assertEqual(session.read_scope(), scope)
        # The caller gets a copy: editing it leaves the stored scope alone.
        scope['domain'] = 'caller-mutation'
        self.assertEqual(session.read_scope()['domain'], 'qualification')

        store, blobs = session.assets.store, session.assets.blobs
        with closing(store._conn()) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM agent_calls').fetchone()[0], 0)
            scope_event = db.execute(SESSION_EVENT).fetchone()
            self.assertIsNotNone(scope_event)
            blob_hash = json.loads(scope_event['result_json'])['blob_hash']
        sealed = blobs._path(session.principal.brain_id, blob_hash).read_text()
        self.assertTrue(sealed.startswith('enc:'))
        self.assertNotIn('127.0.0.1', sealed)
        self.assertTrue(store.path.is_relative_to(session.root))
        self.assertTrue(blobs.root.is_relative_to(session.root))

    def test_each_actual_environment_uses_fresh_empty_home_and_no_ambient_auth(self):
        session = self.open()
        trial_dir = self.workspace(session, 'trials', 'attempt', nested=True)
        leaked = {
            'ANTHROPIC_API_KEY': 'host-key-never-copy',
            'CLAUDE_CONFIG_DIR': 'host-config-never-copy',
        }
        with patch.dict('os.environ', leaked):
            env_a = session.environment(trial_dir)
            env_b = session.environment(trial_dir)
        self.assertNotEqual(env_a['HOME'], env_b['HOME'])
        for env in (env_a, env_b):
            self.assertEqual(list(Path(env['HOME']).iterdir()), [])
        self.assertTrue(Path(env_a['HOME']).is_relative_to(session.root))
        self.assertEqual(env_a['USERPROFILE'], env_a['HOME'])
        self.assertEqual(env_a['ANTHROPIC_API_KEY'], 'naota-native-qualification-dummy')
        self.assertEqual(env_a['ANTHROPIC_BASE_URL'], self.endpoint)
        self.assertNotIn('CLAUDE_CONFIG_DIR', env_a)
        self.assertNotIn('host-key-never-copy', str(env_a))

    def test_private_environment_supplies_closed_wire_paths_when_posix_base_omits_appdata(self):
        session = self.open()
        trial_dir = self.workspace(session, 'portable-trial')
        base_environment = self.m.worker_environment

        def posix_like(*args, **kwargs):
            env = dict(base_environment(*args, **kwargs))
            env.pop('APPDATA', None)
            env.pop('LOCALAPPDATA', None)
            return env

        with patch.object(self.m, 'worker_environment', side_effect=posix_like):
            env = session.environment(trial_dir)
        home = Path(env['HOME'])
        self.assertEqual(env['APPDATA'], str(home / 'AppData' / 'Roaming'))
        self.assertEqual(env['LOCALAPPDATA'], str(home / 'AppData' / 'Local'))
        self.assertEqual(
            list(home.iterdir()), [], 'preparation leaves the actual private HOME empty'
        )

    def test_foreign_workspace_and_closed_session_never_get_an_environment(self):
        session = self.open()
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(outside.rmdir)
        with self.assertRaises(PermissionError):
            session.environment(outside)
        trial_dir = self.workspace(session, 'trials')
        session.close()
        with self.assertRaises(PermissionError):
            session.environment(trial_dir)
        self.assertEqual(
            session.read_scope()['domain'],
            'qualification',
            'forensic read remains available after close',
        )
        self.assertTrue(session.root.exists())

    def test_parent_traversal_cannot_make_a_foreign_workspace_appear_within_root(self):
        session = self.open()
        neighbour = Path(tempfile.mkdtemp(prefix='qual-outside-', dir=session.root.parent))
        self.addCleanup(neighbour.rmdir)
        sneaky_path = session.root / '..' / neighbour.name
        with self.assertRaises(PermissionError):
            session.environment(sneaky_path)

    def test_expired_environment_and_unsettled_owner_keep_forensic_state_without_cleanup(self):
        session = self.open()
        trial_dir = self.workspace(session, 'trials')
        expires_at = session.scope()['deadline_at']
        with patch.object(self.m.time, 'time', return_value=expires_at):
            with self.assertRaisesRegex(PermissionError, 'expired'):
                session.environment(trial_dir)
        # An owner still registered blocks cleanup, and the forensic state survives it.
        pending_owner = object()
        session._owners.add(pending_owner)
        with self.assertRaisesRegex(RuntimeError, 'owners_unsettled'):
            session.cleanup()
        self.assertTrue(session.root.exists())
        self.assertEqual(session.read_scope()['domain'], 'qualification')
        session._owners.remove(pending_owner)

    def test_actual_scope_blob_corruption_cannot_be_read_as_a_valid_run(self):
        session = self.open()
        with closing(session.assets.store._conn()) as db:
            ref_json = db.execute(SESSION_BLOB_REF).fetchone()[0]
        scope_blob = session.assets.blobs._path(
            session.principal.brain_id, json.loads(ref_json)['blob_hash']
        )
        scope_blob.unlink()
        with self.assertRaises(Exception) as raised:
            session.read_scope()
        self.assertIn(type(raised.exception).__name__, ('AssetUnavailable', 'PermissionError'))

    def test_session_root_cannot_be_reassigned_to_a_foreign_directory(self):
        session = self.open()
        with self.assertRaises(AttributeError):
            session.root = Path(tempfile.gettempdir())

    def test_canonical_profile_seeds_owner_and_recursively_pins_helper_bytes_offline(self):
        import improvement_claude as claude_profile
        import improvement_native_release as native_release
        import test_improvement_native_release as release_cases

        owner_file = 'improvement_qualification_session.py'
        helper_file = 'improvement_qualification_environment.py'
        self.assertIn(
            owner_file,
            claude_profile.PROFILE_SOURCES,
            'qualifier owner omitted from selected profile/release closure',
        )
        tree = release_cases.NativeReleaseTests()
        tree.setUp()
        self.addCleanup(tree.doCleanups)
        for name in set(claude_profile.PROFILE_SOURCES) | set(native_release._SEEDS):
            tree.write_source(name, 'VALUE=1\n')
        owner_source = (
            'import improvement_qualification_environment\nimport claude_agent_sdk\nVALUE=1\n'
        )
        tree.write_source(owner_file, owner_source)
        tree.write_source(helper_file, 'VALUE=2\n')

        digest = self.m.hashlib.sha256
        source_hashes = {
            name: digest((tree.source / name).read_bytes()).hexdigest()
            for name in claude_profile.PROFILE_SOURCES
        }
        engine_pin = release_cases.pin()
        engine_pin['profile_hash'] = native_release._fingerprint(source_hashes)

        def observe():
            return native_release.observe_release(
                engine_pin, source_root=tree.source, site_packages=tree.packages
            )

        # Sources and the RECORD closure are real. The runtime pins and the manifest check are
        # neutralised so this runs on any machine; it says nothing about launching natively.
        inert_runtime = {'executable': {'sha256': '1' * 64}, 'dll': {'sha256': '2' * 64}}
        with (
            patch.object(native_release, '_runtime_pins', return_value=inert_runtime),
            patch(
                'improvement_native_bootstrap.validate_bootstrap_manifest',
                side_effect=lambda value: copy.deepcopy(value),
            ),
        ):
            original = observe()
            for name in (owner_file, helper_file):
                self.assertIn(name, original['content']['source'])
            # Editing the owner breaks the pinned profile hash.
            tree.write_source(owner_file, owner_source + 'CHANGED=1\n')
            with self.assertRaisesRegex(ValueError, 'profile_changed'):
                observe()
            # Editing only the helper is allowed, but the release fingerprint must move.
            tree.write_source(owner_file, owner_source)
            tree.write_source(helper_file, 'VALUE=3\n')
            changed = observe()
            self.assertNotEqual(changed['fingerprint'], original['fingerprint'])
            self.assertNotEqual(
                changed['content']['source'][helper_file],
                original['content']['source'][helper_file],
            )

    def test_closed_bounds_and_dummy_endpoint_refuse_without_opening_authority(self):
        out_of_bounds = (
            {'lifetime_seconds': True},
            {'lifetime_seconds': 0},
            {'lifetime_seconds': 3601},
            {'maximum_queries': True},
            {'maximum_queries': 0},
            {'maximum_queries': 33},
            {'endpoint': 'http://localhost:15432'},
        )
        for changes in out_of_bounds:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    self.open(**changes)


if __name__ == '__main__':
    unittest.main()
