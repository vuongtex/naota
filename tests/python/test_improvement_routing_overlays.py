"""Milestone 4 routing overlays, end to end.

A proposed skill description is scored first. Once applied it changes routing in the main chat
and nowhere else, it can be reverted, and it stops being served the moment the owner edits or
disables the skill file underneath it.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import improvement_routing
import improvement_store
import test_improvement_activation as activation_fixtures
from capability_registry import CapabilityRegistry
from lazy_skill_runtime import LazySkillSource

PROPOSED = 'Doi soat ma hang, so tien, don hang, cong no, hoa don'
DEBT_QUERY = 'doi soat cong no khach hang'
EMAIL_SKILL = b'---\nname: viet-email\ndescription: Soan thu gui khach hang\n---\nWrite email.\n'


def routing_case(query, expected, kind):
    return {'query': query, 'expected': expected, 'kind': kind}


# Five reconcile requests the proposal should win, a neutral request it must not grab, and one
# request that belongs to the email skill.
CASES = [
    routing_case(query, 'report', 'positive')
    for query in (
        'doi soat ma hang giua hai bang',
        'doi soat so tien thanh toan',
        'doi soat don hang ton kho',
        DEBT_QUERY,
        'doi soat hoa don nha cung cap',
    )
]
CASES += [
    routing_case('thoi tiet hom nay', '', 'negative'),
    routing_case('soan thu cam on khach hang', 'viet-email', 'competing'),
]

# Dropping these tables turns a fresh store back into what schema 12 looked like.
TABLES_NEWER_THAN_SCHEMA_12 = (
    'improvement_imports',
    'improvement_refinements',
    'improvement_transfers',
    'improvement_team_trials',
    'improvement_team_pins',
    'improvement_bundle_members',
    'improvement_bundle_activations',
    'improvement_agent_overlays',
    'improvement_agent_procedures',
    'improvement_routing_overlays',
    'improvement_routing_candidates',
)


class RoutingOverlayTests(activation_fixtures.ActivationBase):
    def setUp(self):
        super().setUp()
        email_skill = self.root / 'skills' / 'viet-email' / 'SKILL.md'
        email_skill.parent.mkdir(parents=True, exist_ok=True)
        email_skill.write_bytes(EMAIL_SKILL)
        self.target = self.candidate['target_id']
        self.routing = improvement_routing.Routing(self.assets)

    def score(self, description=PROPOSED, key='routing-evaluate', cases=CASES, routing=None):
        engine = routing or self.routing
        return engine.evaluate(self.owner, self.target, description, cases, event_key=key)

    def apply(self, scored, key):
        return self.routing.apply(self.owner, scored['candidate_id'], event_key=key)

    def routing_on_fresh_registry(self, folder):
        """Routing that ranks with the real skill finder, over a registry of its own."""
        registry = CapabilityRegistry(self.root.parent / folder)
        return improvement_routing.Routing(self.assets, registry=registry)

    def assert_main_chat_unchanged(self):
        self.assertEqual(improvement_routing.main_chat_descriptions(self.root), {})

    def assert_skill_file_intact(self):
        self.assertEqual(self.canonical, self.skill.read_bytes())

    def test_scoring_stores_one_candidate_and_replays_by_event_key(self):
        first = self.score()
        self.assertEqual(first['verdict'], 'eligible')
        self.assertEqual(first['report']['outcomes']['win'], 5)
        # Repeating the event key returns the stored answer instead of minting a candidate.
        self.assertEqual(self.score(), first)
        listed = self.routing.candidates(self.owner, target_id=self.target)
        self.assertEqual(listed[0]['candidate_id'], first['candidate_id'])
        self.assert_skill_file_intact()

    def test_applied_overlay_feeds_main_chat_routing_and_reverts_cleanly(self):
        scored = self.score()
        self.assert_main_chat_unchanged()
        overlay = self.apply(scored, 'routing-apply')
        self.assertEqual(overlay['scope'], {'context': 'main'})

        live_descriptions = improvement_routing.main_chat_descriptions(self.root)
        self.assertEqual(live_descriptions, {'report': PROPOSED})
        source = LazySkillSource(CapabilityRegistry(self.root.parent / 'registry'))
        match = source.resolve(self.root, DEBT_QUERY, descriptions=live_descriptions)
        self.assertEqual((match.action, match.slug), ('load', 'report'))
        self.assertEqual(match.context_item.metadata['routing_description'], 'overlay')
        unrelated = source.resolve(self.root, DEBT_QUERY, descriptions={'other': 'x'})
        self.assertNotEqual(unrelated.slug, 'report')

        catalogue = [
            {'slug': 'report', 'description': 'old'},
            {'slug': 'viet-email', 'description': 'e'},
        ]
        rewritten = improvement_routing.with_descriptions(catalogue, live_descriptions)
        self.assertEqual([entry['description'] for entry in rewritten], [PROPOSED, 'e'])
        self.assert_skill_file_intact()

        reverted = self.routing.revert(
            self.owner, overlay['overlay_id'], expected_generation=1, event_key='routing-revert'
        )
        self.assertEqual(reverted['state'], 'reverted')
        self.assert_main_chat_unchanged()

    def test_rejected_score_blocks_apply(self):
        # Claiming the email skill's thank-you request makes the score come back rejected.
        steal_case = routing_case('gui thu cam on khach hang', 'viet-email', 'competing')
        stolen = self.score(
            'Gui thu cam on khach hang moi tuan', key='routing-steal', cases=[steal_case]
        )
        self.assertEqual(stolen['verdict'], 'rejected')
        with self.assertRaisesRegex(PermissionError, 'rejected'):
            self.apply(stolen, 'routing-apply-rejected')

    def test_owner_edit_suspends_the_overlay(self):
        scored = self.score()
        overlay_id = self.apply(scored, 'routing-apply-drift')['overlay_id']
        self.skill.write_bytes(self.canonical + b'\nOwner edit.\n')
        self.assert_main_chat_unchanged()
        self.assertEqual(
            self.routing.reconcile(self.owner),
            [{'overlay_id': overlay_id, 'reason': 'canonical_changed'}],
        )
        with self.assertRaises(improvement_store.ConflictError):
            self.apply(scored, 'routing-apply-after-edit')

    def test_disabled_skill_gets_no_overlay(self):
        self.apply(self.score(), 'routing-apply-disabled')
        disabled_home = self.root / 'skills' / '.disabled' / self.slug
        disabled_home.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self.skill.parent), str(disabled_home))
        self.assert_main_chat_unchanged()

    def test_second_overlay_on_same_skill_is_busy(self):
        self.apply(self.score(), 'routing-apply-one')
        another = self.score('Doi soat cong no va hoa don', key='routing-evaluate-two')
        with self.assertRaisesRegex(improvement_store.ConflictError, 'busy'):
            self.apply(another, 'routing-apply-two')

    def test_live_router_scores_and_refuses_bad_inputs(self):
        live = self.routing_on_fresh_registry('registry-live')
        report = self.score(key='routing-live-eval', routing=live)
        self.assertIn(report['verdict'], ('eligible', 'inconclusive'))
        self.assertEqual(len(report['report']['cases']), len(CASES))

        after_key = self.skill.read_text(encoding='utf-8').split('description:', 1)[1]
        unchanged = after_key.splitlines()[0].strip()
        with self.assertRaisesRegex(ValueError, 'unchanged'):
            self.score(unchanged, key='routing-unchanged', routing=live)
        # The first five cases are all positive: nothing would catch a regression.
        with self.assertRaisesRegex(ValueError, 'regression'):
            self.score(key='routing-no-regression', cases=CASES[:5], routing=live)

        with_translation = self.canonical.replace(
            b'\n---\n', b'\ndescription_en: English text\n---\n', 1
        )
        self.skill.write_bytes(with_translation)
        with self.assertRaisesRegex(ValueError, 'translated'):
            self.score(key='routing-translated', routing=live)

    def test_live_decider_ranks_with_the_overlay(self):
        live = self.routing_on_fresh_registry('registry-index')
        rank = live._decider(self.root)
        plain = rank(DEBT_QUERY, None)
        overlaid = rank(DEBT_QUERY, {'report': PROPOSED})
        self.assertEqual(overlaid['slug'], 'report')
        self.assertIn(overlaid['action'], ('load', 'suggest'))
        self.assertNotEqual(plain, overlaid)
        report = self.score(key='routing-live-index', routing=live)
        self.assertEqual(report['report']['measured_router'], 'naota_skill_finder')

    def test_only_api_turns_see_overlay_text(self):
        import main

        # main repoints the activation module at its own state on import; point it back here.
        activation_fixtures.IA.configure(self.store.path, self.assets.blobs)
        self.apply(self.score(key='routing-prompt-eval'), 'routing-prompt-apply')

        # The router prompt names slugs only. Descriptions ride on the per-turn suggestion,
        # and only an API turn shows and ranks by the overlay.
        root = str(self.root)
        self.assertIn(PROPOSED, main._skill_turn_head(root, '', DEBT_QUERY, overlays=True))
        self.assertNotIn(PROPOSED, main._skill_turn_head(root, '', DEBT_QUERY))
        prompt = main.build_adaptive_source_prompt(root, include_skills=True, routing_overlays=True)
        self.assertIn('report', prompt)
        self.assertNotIn(PROPOSED, prompt)

    def test_task_bound_scope_ignores_live_overlays(self):
        self.apply(self.score(key='routing-scope-eval'), 'routing-scope-apply')
        with patch('improvement_task_skill_scope.has_binding', return_value=True):
            self.assert_main_chat_unchanged()

    def test_upgrade_from_schema_twelve_backs_up_once(self):
        store = self.store
        improvement_store.ensure(store)
        with store._Tx(store) as tx:
            for table in TABLES_NEWER_THAN_SCHEMA_12:
                tx.execute(f'DROP TABLE {table}')
            tx.execute('UPDATE improvement_schema SET version=12 WHERE id=1')

        improvement_store.ensure(store)
        current = improvement_store._schema_version(store)
        self.assertEqual(current, improvement_store.SCHEMA_VERSION)
        pattern = store.path.name + '.pre-improvement-m4-routing.bak'
        copies = list(store.path.parent.glob(pattern))
        self.assertEqual(len(copies), 1)
        with closing(sqlite3.connect(copies[0])) as old_db:
            saved = old_db.execute('SELECT version FROM improvement_schema').fetchone()
            self.assertEqual(saved[0], 12)

        # Running ensure on an up-to-date store has to skip the backup entirely.
        no_more_backups = AssertionError('no second backup')
        with patch.object(store, '_backup_before', side_effect=no_more_backups):
            improvement_store.ensure(store)

    def test_http_evaluate_apply_list_and_reject(self):
        import improvement_activation_api

        app = FastAPI()
        improvement_activation_api.register(
            app,
            improvement_activation_api.ActivationApiDeps(
                activations=lambda: self.activations,
                resolve_brain=lambda value: self.owner.brain_id,
                routing=lambda: self.routing,
            ),
        )
        http = TestClient(app)

        def post_evaluate(description, key):
            body = {
                'target_id': self.target,
                'description': description,
                'cases': CASES,
                'event_key': key,
            }
            return http.post('/improvement-routing/evaluate', json=body)

        scored = post_evaluate(PROPOSED, 'http-routing-eval')
        self.assertEqual(scored.status_code, 200, scored.text)
        candidate_id = scored.json()['routing']['candidate_id']
        apply_url = f'/improvement-routing/{candidate_id}/apply'
        applied = http.post(apply_url, json={'event_key': 'http-routing-apply'}).json()
        overview = http.get(f'/improvement-routing?target_id={self.target}').json()
        self.assertEqual(overview['overlays'][0]['overlay_id'], applied['overlay']['overlay_id'])
        self.assertIn('assistant_chats', overview['coverage']['not_served'])

        oversized = post_evaluate('x' * 1100, 'http-routing-bad')
        self.assertEqual(oversized.status_code, 422)


class CanaryRoutingEngineTests(unittest.TestCase):
    """Phase 8 canary: API engines receive overlay descriptions, CLI engines do not."""

    def descriptions_seen(self, provider_kind):
        """Prepare one canary turn and collect the `descriptions` passed to each skill lookup."""
        import test_adaptive_context_phase8 as phase8
        from adaptive_context_runtime import AdaptiveContextCanary
        from context_compiler import ContextCompiler
        from context_runtime import ObserveRuntime

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            brain = Path(tmp) / 'brain'
            state = Path(tmp) / 'state'
            phase8._write(
                brain / 'skills' / 'webcake' / 'SKILL.md',
                '---\nname: Webcake\ndescription: Xuat landing page Webcake\n---\nBody.',
            )
            settings = phase8._settings('lazy_skill_canary')
            settings['context_runtime']['lazy_skill_canary']['provider_kinds'] = ['api', 'cli']

            registry = CapabilityRegistry(state)
            canary = AdaptiveContextCanary(
                state,
                registry,
                ContextCompiler(registry),
                ObserveRuntime(state, settings_reader=lambda: settings),
                lambda: settings,
            )
            canary.routing_descriptions = lambda _brain: {'webcake': 'Overlay description'}

            received = []
            real_resolve = canary.skills.resolve

            def spy(*args, **kwargs):
                received.append(kwargs.get('descriptions'))
                return real_resolve(*args, **kwargs)

            with patch.object(canary.skills, 'resolve', side_effect=spy):
                canary.prepare(
                    None,
                    'Xuat landing page Webcake',
                    brain,
                    's',
                    phase8._messages(),
                    'dashboard',
                    'groq',
                    'llama-test',
                    provider_kind,
                    lambda _m, _s: 'base',
                )
            return received

    def test_canary_hands_overlays_to_api_engines_only(self):
        self.assertEqual(self.descriptions_seen('api'), [{'webcake': 'Overlay description'}])
        self.assertEqual(self.descriptions_seen('cli'), [None])


if __name__ == '__main__':
    unittest.main()
