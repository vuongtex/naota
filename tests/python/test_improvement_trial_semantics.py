"""Typed source pins keep private inputs apart from the rendered trial context."""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import hashlib
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

SCRATCH = Path(tempfile.mkdtemp(prefix='trial-semantics-'))
for key, child in {
    'NAOTA_STATE_DIR': 'state',
    'BRAIN_PATH': 'brain',
    'BRAINS_DIR': 'brains',
    'OBSIDIAN_VAULT_PATH': 'vault',
    'SOURCES_PATH': 'sources',
}.items():
    os.environ[key] = str(SCRATCH / child)

from improvement_store import _hash

if importlib.util.find_spec('improvement_trial_semantics'):
    import improvement_trial_semantics as S
else:
    S = None


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(S, 'Typed host context source records are missing')
        self.surface = {'kind': 'synthetic-dashboard', 'session_id': 'session-1', 'language': 'en'}
        self.raw = ' Full owner rule\r\n' * 300
        self.owner = {
            'kind': 'file',
            'ref': 'owner-profile',
            'locator': {'root': str(SCRATCH), 'relative': 'profile.md'},
            'role': 'protected',
            'required': True,
            'present': True,
            'identity': _hash('owner-incarnation'),
            'hash': hashlib.sha256(self.raw.encode()).hexdigest(),
            'projection': self.raw,
            'projection_hash': _hash(self.raw),
        }
        self.sql = {
            'kind': 'sql',
            'ref': 'session-membership',
            'locator': {'database': str(SCRATCH / 'sessions.sqlite3'), 'scope': 'session-1'},
            'role': 'authority',
            'required': True,
            'present': True,
            'identity': _hash('database-incarnation'),
            'hash': _hash({'files': [], 'links': []}),
            'projection': {'files': [], 'links': []},
            'projection_hash': _hash({'files': [], 'links': []}),
        }

    def capture(self, sources=None, **changes):
        return S.capture_semantics(
            surface=self.surface,
            sources=sources or [self.owner, self.sql],
            content=changes.pop('content', self.raw + 'Rendered source list.'),
            complete_plan=changes.pop('complete_plan', True),
            **changes,
        )

    def test_typed_sources_and_exact_protected_bytes_are_preserved(self):
        val = self.capture()
        self.assertEqual(val['version'], 2)
        self.assertEqual(val['sources'], [self.owner, self.sql])
        self.assertIn(self.raw, val['baseline_context']['content'])
        self.assertEqual(S.validate_capture(val), val)
        self.assertEqual(val['baseline_context']['coverage'], 'complete')

    def test_rendered_metadata_does_not_implicitly_append_source_payloads(self):
        origin = copy.deepcopy(self.sql)
        origin['projection'] = {
            'internal_permission_projection': 'private evidence, not model input'
        }
        origin['hash'] = origin['projection_hash'] = _hash(origin['projection'])
        val = self.capture([self.owner, origin])
        self.assertNotIn('private evidence', val['baseline_context']['content'])
        self.assertIn('private evidence', str(val['sources']))

    def test_absent_optional_and_new_source_membership_change_the_snapshot(self):
        absent = {
            **self.owner,
            'ref': 'optional-rule',
            'locator': {'root': str(SCRATCH), 'relative': 'optional.md'},
            'required': False,
            'present': False,
            'identity': None,
            'hash': None,
            'projection': None,
            'projection_hash': None,
        }
        leading = self.capture()
        second = self.capture([self.owner, self.sql, absent])
        self.assertNotEqual(leading['plan_hash'], second['plan_hash'])
        self.assertEqual(leading['baseline_context'], second['baseline_context'])
        absent['required'] = True
        with self.assertRaises(ValueError):
            self.capture([self.owner, absent])

    def test_observation_change_preserves_plan_but_changes_capture(self):
        leading = self.capture()
        sql = copy.deepcopy(self.sql)
        sql['projection']['files'] = ['newly-pinned.md']
        sql['hash'] = sql['projection_hash'] = _hash(sql['projection'])
        second = self.capture([self.owner, sql])
        self.assertEqual(leading['plan_hash'], second['plan_hash'])
        self.assertNotEqual(leading, second)

    def test_rehashed_or_truncated_protected_source_cannot_keep_old_raw_hash(self):
        origin = copy.deepcopy(self.owner)
        origin['projection'] = origin['projection'][:100]
        origin['projection_hash'] = _hash(origin['projection'])
        with self.assertRaises(ValueError):
            self.capture([origin])
        with self.assertRaisesRegex(ValueError, 'protected_text_not_rendered'):
            self.capture(content='Owner text was silently omitted')

    def test_closed_fields_role_pairings_and_plan_are_validated(self):
        for edit in (
            {'extra': True},
            {'role': 'volatile'},
            {'kind': 'unknown'},
            {'projection_hash': 'a' * 64},
        ):
            with self.subTest(change=edit), self.assertRaises(ValueError):
                self.capture([{**self.owner, **edit}])
        val = self.capture()
        val['plan_hash'] = 'a' * 64
        with self.assertRaises(ValueError):
            S.validate_capture(val)

    def test_file_locator_is_portable_and_duplicate_ref_or_alias_rejected(self):
        for rel in ('../out.md', 'C:drive.md', 'CON', 'a:stream'):
            with self.subTest(relative=rel), self.assertRaises(ValueError):
                self.capture([{**self.owner, 'locator': {'root': str(SCRATCH), 'relative': rel}}])
        with self.assertRaises(ValueError):
            self.capture([self.owner, {**self.owner, 'ref': 'OWNER-PROFILE'}])
        with self.assertRaises(ValueError):
            self.capture(
                [
                    self.owner,
                    {
                        **self.owner,
                        'ref': 'alias',
                        'locator': {**self.owner['locator'], 'relative': 'PROFILE.md'},
                    },
                ]
            )

    def test_unknown_coverage_is_not_upgraded_and_credentials_reject(self):
        val = self.capture(complete_plan=False)
        self.assertEqual(val['baseline_context']['coverage'], 'unknown')
        with self.assertRaises(ValueError):
            self.capture(content='api_key=sk-' + 'a' * 40)
        origin = copy.deepcopy(self.sql)
        origin['projection'] = {'api_key': 'sensitive-value'}
        origin['hash'] = origin['projection_hash'] = _hash(origin['projection'])
        with self.assertRaises(ValueError):
            self.capture([origin])

    def test_oversize_prompt_or_source_is_rejected_instead_of_cut(self):
        with self.assertRaisesRegex(ValueError, 'large'):
            self.capture(content='x' * (1024 * 1024 + 1))
        with self.assertRaises(ValueError):
            self.capture(complete_plan=1)

    def test_protected_sql_text_and_frozen_runtime_have_distinct_roles(self):
        policies = ' Full project rules\r\n'
        sql = {
            **self.sql,
            'ref': 'project-rules',
            'role': 'protected',
            'projection': policies,
            'hash': _hash(policies),
            'projection_hash': _hash(policies),
        }
        timer = {'clock': '2026-10-23T11:00:00+07:00', 'usage': {'in': 10, 'out': 5}}
        runtime = {
            **self.sql,
            'kind': 'runtime',
            'ref': 'clock-usage',
            'role': 'volatile',
            'locator': {'name': 'frozen_clock_and_usage'},
            'projection': timer,
            'hash': _hash(timer),
            'projection_hash': _hash(timer),
        }
        val = self.capture(
            [self.owner, sql, runtime], content=self.raw + policies + 'Rendered frozen clock'
        )
        self.assertEqual(S.validate_capture(val), val)
        val['sources'][-1]['hash'] = 'a' * 64
        with self.assertRaises(ValueError):
            S.validate_capture(val)

    def test_file_discovery_requires_metadata_instead_of_raw_target_text(self):
        origin = {**self.owner, 'role': 'discovery'}
        with self.assertRaisesRegex(ValueError, 'discovery_metadata'):
            self.capture([origin])


if __name__ == '__main__':
    unittest.main()
