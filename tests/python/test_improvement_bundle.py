"""M6 bundles of an agent procedure plus a skill: the A04 manifest checks and the Q06/Q07
attribution labels, then the service that switches both halves on together and off together."""

import _paths  # noqa: F401  (puts server/ on sys.path)

import sqlite3
import time
import unittest
from contextlib import closing
from unittest import mock

import improvement_bundle
import improvement_store
import test_improvement_activation as activation_tests
import test_improvement_agent_procedures as procedure_tests

ConflictError = improvement_store.ConflictError
PROCEDURE_TEXT = procedure_tests.PROCEDURE
PROCEDURE_ID = 'iap_' + 'a' * 32
SKILL_MEMBER = {'key': 'skill', 'kind': 'skill', 'candidate_id': 'candidate-one'}
PROCEDURE_MEMBER = {
    'key': 'procedure',
    'kind': 'procedure',
    'procedure_id': PROCEDURE_ID,
    'surfaces': ['dm'],
}
FAR_FUTURE = 10**10
# The tables added from the M6 step on; dropping them takes the store back to version 14.
BUNDLE_ERA_TABLES = (
    'improvement_imports',
    'improvement_refinements',
    'improvement_transfers',
    'improvement_team_trials',
    'improvement_team_pins',
    'improvement_bundle_members',
    'improvement_bundle_activations',
)


def manifest(**overrides):
    """A valid two member manifest for `ke-toan`; keyword arguments replace top level fields."""
    return {
        'agent': 'ke-toan',
        'members': [dict(SKILL_MEMBER), dict(PROCEDURE_MEMBER)],
        'depends_on': {'procedure': ['skill']},
        **overrides,
    }


def with_procedure(**fields):
    """The standard manifest with some fields of its procedure member replaced."""
    return manifest(members=[SKILL_MEMBER, {**PROCEDURE_MEMBER, **fields}])


def interaction(agent_only, skill_only, combined):
    labels = improvement_bundle.attribution(
        {'agent_only': agent_only, 'skill_only': skill_only, 'combined': combined}
    )
    return labels['interaction']


def kinds_to_pointers(bundle):
    return {member['kind']: member['pointer_id'] for member in bundle['members']}


class ManifestTests(unittest.TestCase):
    def test_members_are_ordered_after_what_they_depend_on(self):
        ordered = improvement_bundle.validate(manifest())
        self.assertEqual(ordered['order'], ['skill', 'procedure'])
        unordered = improvement_bundle.validate(manifest(depends_on={}))
        self.assertEqual(unordered['order'], ['procedure', 'skill'])

    def test_bad_manifests_are_refused_with_their_reason(self):
        repeated_kind = {**SKILL_MEMBER, 'key': 'skill2'}
        bad_by_reason = {
            'bundle_dependency_cycle': manifest(
                depends_on={'procedure': ['skill'], 'skill': ['procedure']}
            ),
            'bundle_dependency_unknown': manifest(depends_on={'procedure': ['helper']}),
            'bundle_needs_two_members': manifest(members=[SKILL_MEMBER]),
            'bundle_member_kind_repeated': manifest(members=[SKILL_MEMBER, repeated_kind]),
            'bundle_surface_not_covered': with_procedure(surfaces=['dm', 'team']),
            'invalid_bundle_member': with_procedure(procedure_id='../x'),
            'invalid_bundle_manifest': {**manifest(), 'extra': 1},
            'invalid_agent_surfaces': with_procedure(surfaces=[]),
        }
        for expected, draft in bad_by_reason.items():
            with self.subTest(reason=expected), self.assertRaisesRegex(ValueError, expected):
                improvement_bundle.validate(draft)
        # Members carry no extra fields of their own, a helper path for example.
        pathed_skill = {**SKILL_MEMBER, 'path': 'skills/x'}
        with self.assertRaisesRegex(ValueError, 'invalid_bundle_member'):
            improvement_bundle.validate(manifest(members=[pathed_skill, PROCEDURE_MEMBER]))


class AttributionTests(unittest.TestCase):
    def test_a_combined_arm_alone_cannot_split_the_credit(self):
        self.assertEqual(
            improvement_bundle.attribution({'combined': 'win'}),
            {
                'bundle': 'win',
                'agent': 'confounded',
                'skill': 'confounded',
                'interaction': 'not_measured',
            },
        )

    def test_interaction_is_read_from_the_combined_arm_itself(self):
        self.assertEqual(interaction('win', 'win', 'loss'), 'conflict')
        self.assertEqual(interaction('tie', 'tie', 'win'), 'synergy')
        self.assertEqual(interaction('win', 'tie', 'win'), 'consistent')
        self.assertEqual(interaction('unknown', 'win', 'win'), 'unknown')
        unusable = ({}, {'combined': 'great'}, {'combined': 'win', 'helper_only': 'win'})
        for arms in unusable:
            with self.assertRaises(ValueError):
                improvement_bundle.attribution(arms)


class BundleServiceTests(procedure_tests.AgentProcedureBase):
    def setUp(self):
        super().setUp()
        self.bundles = improvement_bundle.Bundles(
            self.assets, activations=self.activations, procedures=self.service
        )
        self.procedure = self.stage()

    def bundle_manifest(self):
        skill = {'key': 'skill', 'kind': 'skill', 'candidate_id': self.candidate['candidate_id']}
        staged_id = self.procedure['procedure_id']
        procedure = {**PROCEDURE_MEMBER, 'procedure_id': staged_id, 'surfaces': ['dm']}
        return {'members': [skill, procedure], 'depends_on': {'procedure': ['skill']}}

    def apply(self, key='bundle-apply', confirmed=True):
        draft = self.bundle_manifest()
        return self.bundles.apply(
            self.owner, 'ke-toan', draft, owner_confirmed=confirmed, event_key=key
        )

    def revert(self, bundle, generation, key):
        return self.bundles.revert(
            self.owner, bundle['bundle_id'], expected_generation=generation, event_key=key
        )

    def served_skill(self):
        return activation_tests.ActivationBase.seen(self, 'ke-toan')

    def served_procedure(self, skill_served=True, session_created_at=None):
        import improvement_agent

        agent_text, memory_text = self.files['ke-toan']
        return improvement_agent.effective_procedure(
            self.root,
            self.keys['ke-toan'],
            'dm',
            agent_text=agent_text,
            memory_text=memory_text,
            skill_served=skill_served,
            session_created_at=session_created_at,
        )

    def assert_both_canonical(self):
        self.assertEqual(self.served_skill(), self.canonical)
        self.assertEqual(self.served_procedure(), '')

    def nothing_active(self, rows):
        return not any(row['state'] == 'active' for row in rows)

    def latest_state(self, rows):
        return rows[0]['state']

    def test_both_halves_go_live_together_and_leave_together(self):
        with self.assertRaisesRegex(PermissionError, 'confirmation'):
            self.apply(confirmed=False)
        live = self.apply()
        self.assertEqual((live['state'], live['evidence_level']), ('active', 'manual_trial'))
        member_kinds = sorted(member['kind'] for member in live['members'])
        self.assertEqual(member_kinds, ['procedure', 'skill'])
        # Repeating the event key returns the very same bundle.
        self.assertEqual(self.apply(), live)
        self.assertEqual(self.served_skill(), self.overlay())
        self.assertIn(PROCEDURE_TEXT, self.served_procedure())
        self.assertEqual(self.skill.read_bytes(), self.canonical)
        with self.assertRaisesRegex(ConflictError, 'stale'):
            self.revert(live, 1, 'bundle-revert-stale')
        undone = self.revert(live, live['generation'], 'bundle-revert')
        self.assertEqual(undone['state'], 'reverted')
        self.assert_both_canonical()
        self.assertEqual(self.latest_state(self.service.overlays(self.owner)), 'reverted')

    def test_reverting_one_member_retires_the_bundle(self):
        live = self.apply()
        pointer = kinds_to_pointers(live)
        self.service.revert(
            self.owner, pointer['procedure'], expected_generation=1, event_key='member-revert'
        )
        # The skill half disappears at read time already, before reconcile has had a chance.
        self.assertEqual(self.served_skill(), self.canonical)
        retired = self.bundles.reconcile(self.owner)
        self.assertEqual(
            retired, [{'bundle_id': live['bundle_id'], 'reason': 'member_unavailable'}]
        )
        state_sql = 'SELECT state FROM improvement_activations WHERE id=?'
        with closing(sqlite3.connect(self.store.path)) as db:
            (skill_state,) = db.execute(state_sql, (pointer['skill'],)).fetchone()
            self.assertEqual(skill_state, 'reverted')

    def test_owner_edit_to_the_skill_hides_the_procedure(self):
        bundle_id = self.apply()['bundle_id']
        self.skill.write_bytes(self.canonical + b'\nOwner edit.\n')
        self.assertEqual(self.served_procedure(), '')
        retired = self.bundles.reconcile(self.owner)
        self.assertEqual(retired, [{'bundle_id': bundle_id, 'reason': 'member_unavailable'}])
        # Putting the old bytes back does not revive the bundle on its own.
        self.skill.write_bytes(self.canonical)
        self.assert_both_canonical()

    def test_procedure_is_served_only_alongside_its_skill(self):
        self.apply()
        # Channels that never load the skill (Telegram, CLI, native-skill engines) get neither half.
        self.assertEqual(self.served_procedure(skill_served=False), '')
        # Every new turn gets the skill half, so older sessions are not pinned to the old prompt.
        self.assertIn(PROCEDURE_TEXT, self.served_procedure(session_created_at=1.0))

    def test_revoking_the_edit_authority_hides_the_procedure(self):
        import improvement_candidate_records

        bundle_id = self.apply()['bundle_id']
        authority_sql = 'SELECT id FROM improvement_candidate_authorities WHERE candidate_id=?'
        grant_sql = (
            'SELECT generation FROM improvement_candidate_authority_grants WHERE authority_id=?'
        )
        with closing(sqlite3.connect(self.store.path)) as db:
            (authority,) = db.execute(authority_sql, (self.candidate['candidate_id'],)).fetchone()
            (generation,) = db.execute(grant_sql, (authority,)).fetchone()
        records = improvement_candidate_records.CandidateRecords(self.assets)
        records.revoke_authority(
            self.owner, authority, expected_generation=generation, event_key='revoke-authority'
        )
        self.assertEqual(self.served_skill(), self.canonical)
        self.assertEqual(self.served_procedure(), '')
        self.assertEqual(self.bundles.reconcile(self.owner)[0]['bundle_id'], bundle_id)

    def test_member_pointers_left_behind_are_swept_back(self):
        live = self.apply()
        pointer = kinds_to_pointers(live)
        # Stand in for a crash or an error that leaves both members in place.
        with mock.patch.object(improvement_bundle.Bundles, '_revert_all', return_value=False):
            self.revert(live, live['generation'], 'bundle-revert-strand')
        # The skill can be reverted on its own again ...
        self.assertEqual(self.bundles.member_of(self.owner, 'skill', pointer['skill']), '')
        # ... and neither half is served once the bundle is gone.
        self.assert_both_canonical()
        self.bundles.reconcile(self.owner)
        self.assertEqual(self.latest_state(self.activations.list(self.owner)), 'reverted')
        self.assertEqual(self.latest_state(self.service.overlays(self.owner)), 'reverted')

    def test_reconcile_taking_over_a_stuck_apply_wins_alone(self):
        apply_member = improvement_bundle.Bundles._apply_member
        takeovers = []

        def hang_after_skill(service, principal, bundle_id, agent_slug, clean, member_key):
            apply_member(service, principal, bundle_id, agent_slug, clean, member_key)
            if member_key == 'skill':
                # Make the apply look stuck for ages, so the reconcile below takes it over.
                service.clock = lambda: FAR_FUTURE
                takeovers.append(self.bundles.reconcile(self.owner))

        self.bundles.clock = time.time
        hanging = mock.patch.object(improvement_bundle.Bundles, '_apply_member', hang_after_skill)
        with hanging, self.assertRaisesRegex(ConflictError, 'interrupted'):
            self.apply()
        self.assertEqual(takeovers[0][0]['reason'], 'interrupted')
        self.assertEqual(self.latest_state(self.bundles.list(self.owner)), 'failed')
        self.assert_both_canonical()
        self.assertTrue(self.nothing_active(self.activations.list(self.owner)))
        self.assertTrue(self.nothing_active(self.service.overlays(self.owner)))

    def test_a_failing_member_rolls_the_rest_back(self):
        on_team = self.stage(PROCEDURE_TEXT + ' Them buoc.', key='stage-standalone')
        self.service.apply(
            self.owner,
            on_team['procedure_id'],
            ['team'],
            owner_confirmed=True,
            event_key='standalone',
        )
        with self.assertRaisesRegex(ConflictError, 'agent_overlay_busy'):
            self.apply()
        newest = self.bundles.list(self.owner)[0]
        self.assertEqual((newest['state'], newest['reason']), ('failed', 'member_apply_failed'))
        self.assertEqual(self.served_skill(), self.canonical)
        self.assertEqual(self.latest_state(self.activations.list(self.owner)), 'reverted')

    def test_a_crash_mid_apply_serves_nothing_and_is_recovered_later(self):
        apply_member = improvement_bundle.Bundles._apply_member

        def crash_after_skill(service, principal, bundle_id, agent_slug, clean, member_key):
            apply_member(service, principal, bundle_id, agent_slug, clean, member_key)
            if member_key == 'skill':
                raise SystemExit('process died')

        crashing = mock.patch.object(improvement_bundle.Bundles, '_apply_member', crash_after_skill)
        with crashing, self.assertRaises(SystemExit):
            self.apply()
        self.assertEqual(self.latest_state(self.bundles.list(self.owner)), 'applying')
        self.assertEqual(self.latest_state(self.activations.list(self.owner)), 'active')
        # The skill row is active, but the bundle gate hides the half applied bundle.
        self.assertEqual(self.served_skill(), self.canonical)
        # Still too recent to declare dead: the apply might be running.
        self.assertEqual(self.bundles.reconcile(self.owner), [])
        self.bundles.clock = lambda: FAR_FUTURE
        self.assertEqual(self.bundles.reconcile(self.owner)[0]['reason'], 'interrupted')
        self.assertEqual(self.latest_state(self.bundles.list(self.owner)), 'failed')
        self.assertEqual(self.latest_state(self.activations.list(self.owner)), 'reverted')

    def test_an_assistant_holds_one_bundle_at_a_time(self):
        self.apply()
        with self.assertRaisesRegex(ConflictError, 'bundle_busy'):
            self.apply(key='bundle-apply-2')

    def test_procedure_staged_for_another_assistant_is_refused(self):
        sales_procedure = self.stage(agent='ban-hang', key='stage-foreign')
        draft = self.bundle_manifest()
        draft['members'][1]['procedure_id'] = sales_procedure['procedure_id']
        with self.assertRaisesRegex(PermissionError, 'bundle_member_unavailable'):
            self.bundles.apply(
                self.owner, 'ke-toan', draft, owner_confirmed=True, event_key='bundle-foreign'
            )

    def test_upgrade_from_version_fourteen_creates_tables_and_backs_up_once(self):
        import improvement_bundle_schema as bundle_schema

        improvement_store.ensure(self.store)
        exists_sql = 'SELECT 1 FROM sqlite_master WHERE name=?'
        with self.store._Tx(self.store) as tx:
            for table in BUNDLE_ERA_TABLES:
                tx.execute(f'DROP TABLE {table}')
            left = [n for n in bundle_schema._NAMES if tx.execute(exists_sql, (n,)).fetchone()]
            self.assertFalse(left)
            tx.execute('UPDATE improvement_schema SET version=14 WHERE id=1')
        improvement_store.ensure(self.store)
        current = improvement_store._schema_version(self.store)
        self.assertEqual(current, improvement_store.SCHEMA_VERSION)
        backup_glob = self.store.path.name + '.pre-improvement-m6-bundles.bak'
        self.assertEqual(len(list(self.store.path.parent.glob(backup_glob))), 1)
        second_backup = AssertionError('no second backup')
        with mock.patch.object(self.store, '_backup_before', side_effect=second_backup):
            improvement_store.ensure(self.store)

    def test_http_apply_list_revert_and_member_revert_is_refused(self):
        import fastapi
        import fastapi.testclient

        import improvement_activation_api as activation_api

        routes_app = fastapi.FastAPI()
        activation_api.register(
            routes_app,
            activation_api.ActivationApiDeps(
                activations=lambda: self.activations,
                resolve_brain=lambda value: self.owner.brain_id,
                agents=lambda: self.service,
                bundles=lambda: self.bundles,
            ),
        )
        http = fastapi.testclient.TestClient(routes_app)

        def post_bundle(draft, key):
            payload = {
                'agent': 'ke-toan',
                'manifest': draft,
                'owner_confirmed': True,
                'event_key': key,
            }
            return http.post('/improvement-agent-bundles', json=payload)

        def revert_at(path, generation, key):
            return http.post(path, json={'expected_generation': generation, 'event_key': key})

        created = post_bundle(self.bundle_manifest(), 'http-bundle-apply')
        self.assertEqual(created.status_code, 200, created.text)
        live = created.json()['bundle']
        pointer = kinds_to_pointers(live)

        member_skill = revert_at(
            f'/improvement-activations/{pointer["skill"]}/revert', 1, 'http-member-revert'
        )
        self.assertEqual(
            (member_skill.status_code, member_skill.json()['reason']),
            (409, 'bundle_member_revert_with_bundle'),
        )
        member_overlay = revert_at(
            f'/improvement-agent-overlays/{pointer["procedure"]}/revert', 1, 'http-member-revert-2'
        )
        self.assertEqual(member_overlay.status_code, 409)

        listed = http.get('/improvement-agent-bundles?agent=ke-toan').json()['bundles']
        self.assertEqual(listed[0]['bundle_id'], live['bundle_id'])
        whole = revert_at(
            f'/improvement-agent-bundles/{live["bundle_id"]}/revert',
            live['generation'],
            'http-bundle-revert',
        )
        self.assertEqual(whole.json()['bundle']['state'], 'reverted')
        self.assertEqual(post_bundle({'members': []}, 'http-bundle-bad').status_code, 422)


if __name__ == '__main__':
    unittest.main()
