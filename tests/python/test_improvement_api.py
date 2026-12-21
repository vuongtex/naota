"""The owner's improvement metadata routes are loaded lazily and kept away from engines, live
brains and server startup."""

import _paths  # noqa: F401  (puts server/ on sys.path)

import importlib.util
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WORKDIR = Path(tempfile.mkdtemp(prefix='imp-api-'))
FOLDER_FOR_VARIABLE = {
    'NAOTA_STATE_DIR': 'state',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'BRAIN_PATH': 'brain',
    'SOURCES_PATH': 'sources',
}
os.environ.update({name: str(WORKDIR / sub) for name, sub in FOLDER_FOR_VARIABLE.items()})
DEFAULT_BRAIN = WORKDIR / 'brains' / 'Brain Default'
DEFAULT_BRAIN.mkdir(parents=True)

import fastapi  # noqa: E402
import improvement_store  # noqa: E402
import resonance_store  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from improvement_blobs import RevisionBlobs  # noqa: E402

# Imported only when present, so a tree without the routes fails with a clear message instead.
improvement_api = None
if importlib.util.find_spec('improvement_api'):
    import improvement_api

OWNER_COOKIE = {'naota_session': 'owner-cookie'}
POLICY = '/improvement-policy'
TARGETS = '/improvement-targets'


def real_main():
    """The full app; imported inside the tests because loading it is slow."""
    import main

    return main


class ImprovementApiTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(improvement_api, 'Owner improvement routes are not implemented')
        case = Path(tempfile.mkdtemp(prefix='case-', dir=WORKDIR))
        self.brain = case / 'brain'
        self.other_brain = case / 'other'
        self.brain.mkdir()
        self.other_brain.mkdir()
        skill_md = self.brain / 'skills' / 'report' / 'SKILL.md'
        skill_md.parent.mkdir(parents=True)
        skill_md.write_text('---\nname: Report\n---\nOwner body\n', encoding='utf-8')
        self.db_path = case / 'resonance.sqlite3'
        self.write_store = None
        self.write_opens = 0
        blob_dir = case / 'assets'
        brains = {'brain': self.brain, 'other': self.other_brain}

        def reader():
            return improvement_store.read_existing(self.db_path, RevisionBlobs(blob_dir))

        def writer():
            # Counted, because read-only requests must never open the writable store.
            self.write_opens += 1
            if self.write_store is None:
                self.write_store = improvement_store.ImprovementStore(
                    resonance_store.GoalStore(self.db_path), RevisionBlobs(blob_dir)
                )
            return self.write_store

        def brain_path(name):
            try:
                return str(brains[name])
            except KeyError:
                raise ValueError('unknown_brain') from None

        routes = fastapi.FastAPI()
        improvement_api.register(
            routes, improvement_api.ImprovementApiDeps(reader, writer, brain_path)
        )
        self.client = TestClient(routes)

    def capture(self, **extra):
        payload = {'kind': 'skill', 'slug': 'report', 'event_key': 'capture-api-0001', **extra}
        return self.client.post(f'{TARGETS}/capture', json=payload)

    def put_policy(self, mode, version, event_key, **kwargs):
        payload = {'mode': mode, 'expected_version': version, 'event_key': event_key}
        return self.client.put(POLICY, json=payload, **kwargs)

    def listed_targets(self):
        return self.client.get(TARGETS).json()['targets']

    def test_get_default_and_targets_creates_no_state(self):
        response = self.client.get(POLICY)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['policy'], {'mode': 'suggest', 'version': 0})
        self.assertFalse(data['capabilities']['trial'])
        self.assertFalse(data['capabilities']['activation'])
        self.assertEqual(self.listed_targets(), [])
        self.assertEqual(self.write_opens, 0)
        self.assertFalse(self.db_path.exists())

    def test_capture_history_and_repeated_request_are_safe(self):
        response = self.capture()
        self.assertEqual(response.status_code, 200, response.text)
        record = response.json()['capture']
        repeat = self.capture().json()['capture']
        self.assertEqual(record, repeat)
        history_url = f'{TARGETS}/{record["target_id"]}/revisions'
        history = self.client.get(history_url)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.json()['revisions']), 1)
        # Metadata only: neither the skill body nor the encrypted blob name leaks out.
        self.assertNotIn('Owner body', history.text)
        self.assertNotIn('.enc', history.text)
        foreign = self.client.get(history_url, params={'brain': 'other'})
        self.assertEqual(foreign.status_code, 404)

    def test_payload_cannot_claim_actor_or_protected_source_fields(self):
        for forged in (
            {'actor': 'owner'},
            {'source_hash': 'fake'},
            {'brain': 'other'},
            {'ownership': 'user_managed'},
        ):
            with self.subTest(extra=forged):
                self.assertEqual(self.capture(**forged).status_code, 422)
        self.assertEqual(self.write_opens, 0)

    def test_off_and_unsupported_policy_do_not_run_or_capture(self):
        switched_off = self.put_policy('off', 0, 'policy-off-0001')
        self.assertEqual(switched_off.status_code, 200, switched_off.text)
        refused = self.capture()
        self.assertEqual(refused.status_code, 403)
        unsupported = self.put_policy('trial', 1, 'policy-trial-0001')
        self.assertEqual(unsupported.status_code, 422)
        self.assertEqual(self.listed_targets(), [])

    def test_stale_generation_and_unknown_brain_do_not_mutate_default(self):
        record = self.capture().json()['capture']
        outdated = self.client.post(
            f'{TARGETS}/{record["target_id"]}/retire',
            json={'expected_generation': 42, 'event_key': 'retire-stale-0001'},
        )
        self.assertEqual(outdated.status_code, 409)
        missing = {'brain': 'missing'}
        self.assertEqual(self.client.get(POLICY, params=missing).status_code, 404)
        wrong_brain = self.put_policy('off', 0, 'wrong-brain-0001', params=missing)
        self.assertEqual(wrong_brain.status_code, 404)
        mode = self.client.get(POLICY).json()['policy']['mode']
        self.assertEqual(mode, 'suggest')

    def test_retire_is_explicit_and_idempotent(self):
        record = self.capture().json()['capture']
        url = f'{TARGETS}/{record["target_id"]}/retire'
        payload = {'expected_generation': 1, 'event_key': 'retire-api-0001'}
        once = self.client.post(url, json=payload)
        self.assertEqual(once.status_code, 200, once.text)
        twice = self.client.post(url, json=payload)
        self.assertEqual(once.json(), twice.json())
        self.assertEqual(self.listed_targets(), [])


def signed_in_owner(main):
    """Patches under which the real app's login gate lets OWNER_COOKIE through."""
    return (
        mock.patch.object(main.cfgmod, 'gate_active', return_value=True),
        mock.patch.object(main.cfgmod, 'valid_session', return_value=True),
    )


def owner_client(main):
    return TestClient(main.app, base_url='http://testserver')


class MainSecurityTests(unittest.TestCase):
    def test_installed_status_reads_never_initialize_the_runtime_store(self):
        main = real_main()
        state = Path(tempfile.mkdtemp(prefix='installed-', dir=WORKDIR))
        installed = improvement_store.ImprovementStore(
            resonance_store.GoalStore(state / 'resonance.sqlite3'),
            RevisionBlobs(state / 'improvement'),
        )
        owner = resonance_store.Principal('owner', 'owner', str(DEFAULT_BRAIN.resolve()))
        installed.set_policy(owner, 'off', expected_version=0, event_key='installed-policy')
        gate, session = signed_in_owner(main)
        runtime_forbidden = AssertionError('Status initialized runtime store')
        with (
            mock.patch.object(main.cfgmod, 'STATE_DIR', state),
            mock.patch.object(main, '_resonance_store', side_effect=runtime_forbidden),
            gate,
            session,
        ):
            client = owner_client(main)
            policy = client.get(POLICY, cookies=OWNER_COOKIE)
            self.assertEqual(policy.status_code, 200, policy.text)
            self.assertEqual(policy.json()['policy'], {'mode': 'off', 'version': 1})
            listed = client.get(TARGETS, cookies=OWNER_COOKIE).json()['targets']
            self.assertEqual(listed, [])

    def test_real_status_does_not_migrate_an_existing_legacy_database(self):
        self.assertIsNotNone(improvement_api)
        main = real_main()
        state = Path(tempfile.mkdtemp(prefix='legacy-', dir=WORKDIR))
        old_db = state / 'resonance.sqlite3'
        with sqlite3.connect(old_db) as db:
            db.execute('CREATE TABLE legacy_marker(value TEXT)')
        gate, session = signed_in_owner(main)
        with (
            mock.patch.object(main.cfgmod, 'STATE_DIR', state),
            mock.patch.object(resonance_store, 'STATE_DIR', state),
            mock.patch.object(main, '_RESONANCE_STORE', None),
            gate,
            session,
        ):
            policy = owner_client(main).get(POLICY, cookies=OWNER_COOKIE)
            self.assertEqual(policy.status_code, 200, policy.text)
            self.assertEqual(policy.json()['policy'], {'mode': 'suggest', 'version': 0})
        with sqlite3.connect(old_db) as db:
            names = [
                name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            ]
        self.assertEqual(
            names, ['legacy_marker'], 'A metadata status read must not run GoalStore migrations'
        )

    def test_real_main_keeps_auth_and_csrf_gates_on_new_routes(self):
        self.assertIsNotNone(
            improvement_api, 'Improvement routes must exist before checking main wiring'
        )
        main = real_main()
        client = owner_client(main)

        def owner_cookie_only(cookie):
            return cookie == 'owner-cookie'

        with (
            mock.patch.object(main.cfgmod, 'gate_active', return_value=True),
            mock.patch.object(main.cfgmod, 'valid_session', side_effect=owner_cookie_only),
            mock.patch.object(main, '_token_ok', return_value=False),
        ):
            self.assertEqual(client.get(POLICY).status_code, 401)
            csrf = client.put(
                POLICY,
                headers={'origin': 'https://foreign.example'},
                cookies=OWNER_COOKIE,
                json={'mode': 'off', 'expected_version': 0, 'event_key': 'csrf-rejected-0001'},
            )
            self.assertEqual(csrf.status_code, 403)
            signed_in = client.get(POLICY, cookies=OWNER_COOKIE)
            self.assertEqual(signed_in.status_code, 200, signed_in.text)
            elsewhere = client.get(
                POLICY, params={'brain': str(WORKDIR / 'missing')}, cookies=OWNER_COOKIE
            )
            self.assertEqual(elsewhere.status_code, 404)


if __name__ == '__main__':
    unittest.main()
