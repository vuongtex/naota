"""M2E manual activation: the owner picks one assistant scope, revert just moves a pointer back,
and any drift of the canonical skill suspends the activation.

Other improvement tests subclass `ActivationBase` and read `AGENTS`, `IA` and `SR` from here.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio
import hashlib
import shutil
import sqlite3
import unittest
from contextlib import ExitStack, closing, contextmanager
from pathlib import Path
from unittest import mock

import improvement_activation as IA
import improvement_store
import skill_router as SR
import test_improvement_comparison_plans as plans
import turn_context

AGENTS = {'ke-toan': 'agent-ke-toan-1', 'ban-hang': 'agent-ban-hang-1'}
ACCOUNTANT = 'ke-toan'
SALES = 'ban-hang'
# Tables that later schema versions add; a version 10 store has none of them.
LATER_TABLES = (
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
CANARY_TABLES = (
    'improvement_canaries',
    'improvement_canary_exposures',
    'improvement_canary_verdicts',
    'improvement_auto_scopes',
)
HAS_ACTIVATIONS = "SELECT 1 FROM sqlite_master WHERE name='improvement_activations'"
ConflictError = improvement_store.ConflictError
SchemaError = improvement_store.SchemaError


def make_report(report_id, kind, verdict, *, numeric_gate=False, complete=True):
    """A comparison report in the shape apply_evidence reads."""
    pilot = {'numeric_gate': numeric_gate}
    verdict_summary = {'mechanical_verdict': verdict, 'complete': complete, 'pilot': pilot}
    return {'report_id': report_id, 'kind': kind, 'summary': verdict_summary}


def agent_ref(slug):
    return {'key': AGENTS[slug], 'slug': slug}


def hub_module():
    """mcp_hub is heavy, so it is only imported by the tests that need it."""
    import mcp_hub

    return mcp_hub


@contextmanager
def bound_turn(turn):
    """Bind `turn` as the current turn for the duration of the block."""
    with ExitStack() as stack:
        stack.callback(turn_context.reset, turn_context.bind(turn))
        yield


class ApplyEvidenceTests(unittest.TestCase):
    def test_no_report_is_a_manual_trial(self):
        level, _evidence = IA.apply_evidence([])
        self.assertEqual(level, 'manual_trial')

    def test_rejected_report_blocks_apply(self):
        rejected = make_report('r1', 'tuning', 'rejected')
        with self.assertRaisesRegex(PermissionError, 'rejected'):
            IA.apply_evidence([rejected])

    def test_tuning_eligible_is_not_qualified(self):
        level, evidence = IA.apply_evidence([make_report('r1', 'tuning', 'eligible')])
        self.assertEqual(level, 'manual_trial')
        self.assertEqual(evidence['business_eligibility'], 'unverified')

    def test_final_numeric_gate_is_qualified_but_business_unverified(self):
        tuning = make_report('r1', 'tuning', 'eligible')
        final = make_report('r2', 'final', 'eligible', numeric_gate=True)
        level, evidence = IA.apply_evidence([tuning, final])
        self.assertEqual(level, 'qualified')
        self.assertEqual(evidence['business_eligibility'], 'unverified')
        cited = [entry['report_id'] for entry in evidence['reports']]
        self.assertEqual(cited, ['r1', 'r2'])

    def test_final_without_numeric_gate_stays_manual(self):
        level, _evidence = IA.apply_evidence([make_report('r2', 'final', 'inconclusive')])
        self.assertEqual(level, 'manual_trial')


class ActivationBase(unittest.TestCase):
    """One owner brain with a skill, a staged candidate for it and an exact diff authority."""

    def setUp(self):
        plan_case = plans.ComparisonPlanTests()
        plan_case.setUp()
        self.addCleanup(plan_case.doCleanups)
        self.plan_case = plan_case
        self.owner = plan_case.owner
        self.assets = plan_case.assets
        self.store = plan_case.store
        self.root = Path(self.owner.brain_id)
        self.skill = Path(plan_case.f.skill)
        self.candidate = plan_case.h.candidate
        self.exact = plan_case.authoring.authorize_diff(
            self.owner,
            self.candidate['candidate_id'],
            expected_generation=1,
            before_hash=self.candidate['base_hash'],
            after_hash=self.candidate['content_hash'],
            event_key='activation-exact-diff',
        )
        self.activations = IA.Activations(
            self.assets, agent_key=lambda brain, slug: AGENTS.get(slug, '')
        )
        IA.configure(self.store.path, self.assets.blobs)
        self.addCleanup(IA.configure, None, None)
        self.canonical = self.skill.read_bytes()
        self.slug = self.skill.parent.name

    def apply(self, agent='ke-toan', key='apply-ke-toan', candidate=None):
        candidate_id = candidate or self.candidate['candidate_id']
        return self.activations.apply(self.owner, candidate_id, agent, event_key=key)

    def seen(self, agent=None):
        """The skill bytes an owner dashboard chat with `agent` gets, or None when it is hidden."""
        scope = agent_ref(agent) if agent else None
        with bound_turn(turn_context.make('dashboard', la_chu=True, agent=scope)):
            served = IA.effective_skill_asset(self.root, self.slug)
        return None if served is None else served.content

    def overlay(self):
        return self.assets.blobs.read(self.owner.brain_id, self.candidate['content_hash'])


class ActivationTests(ActivationBase):
    def revert(self, activation_id, generation, key, principal=None):
        who = principal or self.owner
        return self.activations.revert(
            who, activation_id, expected_generation=generation, event_key=key
        )

    def reopen_store(self):
        improvement_store.ensure(self.store)

    def stored_version(self):
        return improvement_store._schema_version(self.store)

    def revoke_exact(self, key):
        records = self.plan_case.authoring.records
        records.revoke_authority(
            self.owner, self.exact['authority_id'], expected_generation=1, event_key=key
        )

    def park_skill_as_disabled(self):
        parked = self.root / 'skills' / '.disabled' / self.slug
        parked.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(self.skill.parent), str(parked))
        return parked

    def test_apply_serves_overlay_only_in_the_chosen_assistant_chat(self):
        activation = self.apply()
        self.assertEqual(
            (activation['state'], activation['generation'], activation['evidence_level']),
            ('active', 1, 'manual_trial'),
        )
        self.assertEqual(
            activation['selector'],
            {'context': 'dm', 'agent_key': AGENTS[ACCOUNTANT], 'agent_slug': ACCOUNTANT},
        )
        self.assertEqual(self.seen(ACCOUNTANT), self.overlay())
        self.assertEqual(self.seen(SALES), self.canonical)
        self.assertEqual(self.seen(), self.canonical)
        # The canonical file itself is never written to.
        on_disk = self.skill.read_bytes()
        self.assertEqual(on_disk, self.canonical)
        router_view = SR.read_skill_asset(self.root, self.slug)
        self.assertEqual(router_view.content, self.canonical)

    def test_cli_transport_never_sees_the_overlay(self):
        self.apply()
        chat = turn_context.make('dashboard', agent=agent_ref(ACCOUNTANT))
        with bound_turn(chat), IA.cli_transport():
            served = IA.effective_skill_asset(self.root, self.slug)
            self.assertEqual(served.content, self.canonical)

    def test_apply_is_idempotent_and_one_pointer_per_scope(self):
        initial = self.apply()
        self.assertEqual(self.apply(), initial)
        # The same event key carrying another payload is a conflict.
        with self.assertRaises(ConflictError):
            self.apply(agent=SALES)
        with self.assertRaisesRegex(ConflictError, 'scope_busy'):
            self.apply(key='apply-ke-toan-again')
        sales = self.apply(agent=SALES, key='apply-ban-hang')
        self.assertNotEqual(sales['scope_hash'], initial['scope_hash'])

    def test_revert_moves_pointer_back_and_is_idempotent(self):
        pointer = self.apply()['activation_id']
        with self.assertRaisesRegex(ConflictError, 'stale'):
            self.revert(pointer, 2, 'revert-stale')
        reverted = self.revert(pointer, 1, 'revert-1')
        self.assertEqual((reverted['state'], reverted['generation']), ('reverted', 2))
        replay = self.revert(pointer, 1, 'revert-1')
        self.assertEqual(replay, reverted)
        with self.assertRaisesRegex(ConflictError, 'stale|not_active'):
            self.revert(pointer, 2, 'revert-2')
        self.assertEqual(self.seen(ACCOUNTANT), self.canonical)
        # After a revert the scope is free for a new pointer.
        again = self.apply(key='apply-again')
        self.assertEqual(again['state'], 'active')

    def test_owner_edit_suspends_and_never_merges(self):
        pointer = self.apply()['activation_id']
        owner_text = self.canonical + b'\nOwner added this line.\n'
        self.skill.write_bytes(owner_text)
        self.assertEqual(self.seen(ACCOUNTANT), owner_text)
        suspended = self.activations.reconcile(self.owner)
        self.assertEqual(suspended, [{'activation_id': pointer, 'reason': 'canonical_changed'}])
        current = self.activations.list(self.owner)[0]
        self.assertEqual((current['state'], current['generation']), ('suspended', 2))
        self.assertEqual(self.skill.read_bytes(), owner_text)
        with self.assertRaisesRegex(ConflictError, 'base_changed'):
            self.apply(key='apply-after-edit')

    def test_disabled_skill_is_not_revived(self):
        pointer = self.apply()['activation_id']
        self.park_skill_as_disabled()
        self.assertIsNone(self.seen(ACCOUNTANT))
        suspended = self.activations.reconcile(self.owner)
        self.assertEqual(suspended, [{'activation_id': pointer, 'reason': 'source_unavailable'}])

    def test_revoked_authority_stops_serving_and_suspends(self):
        pointer = self.apply()['activation_id']
        self.revoke_exact('revoke-exact-diff')
        self.assertEqual(self.seen(ACCOUNTANT), self.canonical)
        first_change = self.activations.reconcile(self.owner)[0]
        self.assertEqual(first_change['reason'], 'authority_revoked')
        with self.assertRaisesRegex(PermissionError, 'authority'):
            self.apply(key='apply-revoked')
        listed = self.activations.list(self.owner)
        self.assertEqual(listed[0]['activation_id'], pointer)

    def test_policy_off_refuses_new_apply_but_keeps_owner_accepted_pointer(self):
        self.apply()
        current = self.assets.get_policy(self.owner)['version']
        self.assets.set_policy(self.owner, 'off', expected_version=current, event_key='policy-off')
        self.assertEqual(self.seen(ACCOUNTANT), self.overlay())
        with self.assertRaisesRegex(PermissionError, 'disabled'):
            self.apply(agent=SALES, key='apply-while-off')

    def test_region_authority_alone_cannot_apply(self):
        self.revoke_exact('revoke-before-apply')
        with self.assertRaisesRegex(PermissionError, 'authority'):
            self.apply()

    def test_unknown_agent_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'agent'):
            self.apply(agent='khong-co')

    def test_agent_resolved_only_for_valid_slug_after_cheap_checks(self):
        lookups = []

        def logging_agent_key(brain, slug):
            lookups.append(slug)
            return AGENTS.get(slug, '')

        self.activations.agent_key = logging_agent_key
        for bad_slug in ('../whatever', 'a/b', '', 'x' * 200):
            with self.subTest(bad=bad_slug), self.assertRaisesRegex(ValueError, 'agent'):
                self.apply(agent=bad_slug, key=f'apply-bad-{len(bad_slug)}')
        with self.assertRaises(PermissionError):
            self.apply(key='apply-missing-candidate', candidate='missing-candidate')
        self.assertEqual(lookups, [])

    def test_transient_read_failure_suspends_nothing(self):
        activation = self.apply()
        with mock.patch.object(SR, 'read_skill_asset', return_value=None):
            changes = self.activations.reconcile(self.owner)
            self.assertEqual(changes, [])
        listed = self.activations.list(self.owner)
        self.assertEqual(listed[0]['state'], 'active')
        self.assertEqual(self.seen(ACCOUNTANT), self.overlay())
        self.assertEqual(activation['state'], 'active')

    def test_disable_then_enable_never_revives_the_overlay(self):
        pointer = self.apply()['activation_id']
        parked = self.park_skill_as_disabled()
        # Right after moving the folder the toggle route calls suspend_source.
        suspended = self.activations.suspend_source(self.owner, self.slug)
        self.assertEqual(suspended, [{'activation_id': pointer, 'reason': 'source_unavailable'}])
        shutil.move(str(parked), str(self.skill.parent))
        self.assertEqual(self.seen(ACCOUNTANT), self.canonical)

    def test_recreated_file_with_identical_bytes_is_a_new_target(self):
        pointer = self.apply()['activation_id']

        def inode(path):
            info = path.stat()
            return info.st_dev, info.st_ino

        first_inode = inode(self.skill)
        self.skill.unlink()
        self.skill.write_bytes(self.canonical)
        if inode(self.skill) == first_inode:
            # ext4 and friends give a freed inode straight back. Same bytes in the same inode look
            # exactly like the original, and serving the overlay on such a base does no harm.
            self.skipTest('filesystem reused the inode')
        self.assertEqual(self.seen(ACCOUNTANT), self.canonical)
        suspended = self.activations.reconcile(self.owner)
        self.assertEqual(suspended, [{'activation_id': pointer, 'reason': 'canonical_changed'}])

    def test_other_brain_cannot_read_or_revert(self):
        pointer = self.apply()['activation_id']
        outsider = self.plan_case.f.other
        self.assertEqual(self.activations.list(outsider), [])
        with self.assertRaises(PermissionError):
            self.revert(pointer, 1, 'revert-foreign', principal=outsider)

    def test_rows_cannot_be_rewritten_or_deleted(self):
        pointer = self.apply()['activation_id']
        tampering = (
            'UPDATE improvement_activations SET content_hash=base_hash WHERE id=?',
            "UPDATE improvement_activations SET state='active',generation=generation WHERE id=?",
            'DELETE FROM improvement_activations WHERE id=?',
        )
        with closing(sqlite3.connect(self.store.path)) as db:
            for sql in tampering:
                with self.subTest(statement=sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql, (pointer,))
        self.revert(pointer, 1, 'revert-final')
        revive = "UPDATE improvement_activations SET state='active',generation=3 WHERE id=?"
        with (
            closing(sqlite3.connect(self.store.path)) as db,
            self.assertRaises(sqlite3.IntegrityError),
        ):
            db.execute(revive, (pointer,))

    def test_schema_eleven_is_installed_and_asserted(self):
        self.apply()
        self.assertEqual(self.stored_version(), improvement_store.SCHEMA_VERSION)
        self.assertGreaterEqual(improvement_store.SCHEMA_VERSION, 11)
        # Opening again changes nothing and checks the exact definitions once more.
        self.reopen_store()

    def downgrade_to_ten(self):
        """Turn the store into a released version 10 one: no add-only activation objects yet."""
        import improvement_activation_schema as activation_schema
        import improvement_canary_schema as canary_schema
        import improvement_routing_schema as routing_schema

        def present(tx, name):
            return tx.execute('SELECT 1 FROM sqlite_master WHERE name=?', (name,)).fetchone()

        def canary_object_kind(name):
            if name in CANARY_TABLES:
                return 'TABLE'
            return 'INDEX' if name.endswith('_live') else 'TRIGGER'

        def activation_object_kind(name):
            if name == 'improvement_activations':
                return 'TABLE'
            return 'INDEX' if '_live' in name or '_lookup' in name else 'TRIGGER'

        self.reopen_store()
        with self.store._Tx(self.store) as tx:
            # Dropping a table drops its triggers and index along with it.
            for table in LATER_TABLES:
                tx.execute(f'DROP TABLE IF EXISTS {table}')
            assert not any(present(tx, name) for name in routing_schema._NAMES)
            for name in reversed(canary_schema._NAMES):
                kind = canary_object_kind(name)
                if kind == 'TRIGGER' and not present(tx, name):
                    continue
                tx.execute(f'DROP {kind} IF EXISTS {name}')
            for name in reversed(activation_schema._NAMES):
                tx.execute(f'DROP {activation_object_kind(name)} {name}')
            tx.execute('UPDATE improvement_schema SET version=10 WHERE id=1')

    def history_rows(self):
        """Every row of every improvement table except the schema and activation ones, in order."""
        listing = (
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name LIKE 'improvement_%' AND name NOT IN ('improvement_schema','improvement_activations')"
        )
        with closing(self.store._conn()) as db:
            tables = [name for (name,) in db.execute(listing).fetchall()]
            per_table = {
                t: db.execute(f'SELECT * FROM "{t}" ORDER BY rowid').fetchall() for t in tables
            }
        return [tuple(row) for rows in per_table.values() for row in rows]

    def backup_files(self):
        pattern = self.store.path.name + '.pre-improvement-m2-activations.bak'
        return sorted(str(path) for path in self.store.path.parent.glob(pattern))

    def has_activations_table(self, db):
        return db.execute(HAS_ACTIVATIONS).fetchone()

    def test_ten_to_eleven_adds_tables_keeps_history_and_backs_up_once(self):
        self.downgrade_to_ten()
        rows_before = self.history_rows()
        self.reopen_store()
        self.assertEqual(self.stored_version(), improvement_store.SCHEMA_VERSION)
        self.assertEqual(self.history_rows(), rows_before)
        made = self.backup_files()
        self.assertEqual(len(made), 1)
        with closing(sqlite3.connect(made[0])) as backup:
            (version,) = backup.execute('SELECT version FROM improvement_schema').fetchone()
            self.assertEqual(version, 10)
            self.assertIsNone(self.has_activations_table(backup))
        self.reopen_store()
        self.assertEqual(self.backup_files(), made)
        self.assertEqual(self.apply()['state'], 'active')

    def test_interrupted_ten_to_eleven_rolls_back_and_retry_succeeds(self):
        import improvement_activation_schema as activation_schema

        self.downgrade_to_ten()
        original_check = activation_schema.assert_installed
        failing_check = mock.patch.object(
            activation_schema, 'assert_installed', side_effect=SchemaError('interrupted')
        )
        with failing_check, self.assertRaises(SchemaError):
            self.reopen_store()
        self.assertEqual(self.stored_version(), 10)
        with closing(self.store._conn()) as db:
            self.assertIsNone(self.has_activations_table(db))
        self.assertIs(activation_schema.assert_installed, original_check)
        self.reopen_store()
        self.assertEqual(self.stored_version(), improvement_store.SCHEMA_VERSION)

    def test_partial_activation_objects_on_ten_refuse_before_backup(self):
        self.downgrade_to_ten()
        with self.store._Tx(self.store) as tx:
            tx.execute('CREATE TABLE improvement_activations(private TEXT)')
        with self.assertRaises(SchemaError):
            self.reopen_store()
        self.assertEqual(self.stored_version(), 10)
        self.assertEqual(self.backup_files(), [])


class ActivationConsumerTests(ActivationBase):
    """The real lazy router and the hub skill tool both go through the same resolver."""

    def as_agent(self, agent):
        chat = turn_context.make('dashboard', la_chu=True, agent=agent_ref(agent))
        return bound_turn(chat)

    def skill_tool(self):
        _tools, routes = hub_module()._builtin_tools('full', str(self.root))
        call = routes['naota_use_skill']['call']
        return lambda: asyncio.run(call({'name': self.slug}))

    def test_hub_tool_serves_overlay_in_chosen_chat_and_canonical_over_cli(self):
        hub_module()
        self.apply()

        def as_text(raw):
            return raw.decode().replace('\r\n', '\n')

        overlay_text, canonical_text = as_text(self.overlay()), as_text(self.canonical)
        with mock.patch('skill_usage.bump'):
            for_accountant = self.skill_tool()
            with self.as_agent(ACCOUNTANT):
                accountant_reply = for_accountant()
            self.assertEqual(accountant_reply, overlay_text)
            for_sales = self.skill_tool()
            with self.as_agent(SALES):
                sales_reply = for_sales()
            self.assertEqual(sales_reply, canonical_text)
            with self.as_agent(ACCOUNTANT), IA.cli_transport():
                cli_reply = self.skill_tool()()
            self.assertEqual(cli_reply, canonical_text)

    def test_lazy_router_stays_canonical(self):
        """Phase 8 runs for CLI engines too and never for assistant chats, so it stays canonical."""
        import capability_registry
        import lazy_skill_runtime

        self.apply()
        registry = capability_registry.CapabilityRegistry(Path(self.plan_case.f.root) / 'registry')
        source = lazy_skill_runtime.LazySkillSource(registry)
        with self.as_agent(ACCOUNTANT):
            picked = source.resolve(self.root, self.slug)
        self.assertEqual(picked.action, 'load', picked.reason)
        digest = hashlib.sha256(self.canonical).hexdigest()
        self.assertTrue(picked.context_item.source_ref.endswith(digest))

    def test_http_hub_handler_marks_cli_transport(self):
        mcp_hub = hub_module()
        seen_flags = []

        async def capture_flag(*args, **kwargs):
            seen_flags.append(IA._CLI_TRANSPORT.get())
            return 'ok'

        class TokenOnlyRequest:
            headers = {'authorization': 'Bearer hub-test-token'}

        with (
            mock.patch.object(mcp_hub, 'hub_token', return_value='hub-test-token'),
            mock.patch.object(mcp_hub, 'tra_loi_jsonrpc', side_effect=capture_flag),
        ):
            self.assertEqual(asyncio.run(mcp_hub.handle_http(TokenOnlyRequest())), 'ok')
        self.assertEqual(seen_flags, [True])
        self.assertFalse(IA._CLI_TRANSPORT.get())

    def test_nested_team_or_kanban_work_never_inherits_the_chat_overlay(self):
        self.apply()
        scope = agent_ref(ACCOUNTANT)
        for nested in (
            turn_context.make('team', agent=scope),
            turn_context.make('dashboard', agent=scope, job='kanban:1'),
            turn_context.make('dashboard', agent=scope, team_gate='gate-1'),
        ):
            with bound_turn(nested):
                served = IA.effective_skill_asset(self.root, self.slug)
                self.assertEqual(served.content, self.canonical)


class ActivationApiTests(ActivationBase):
    """The owner HTTP routes on top of the real service; stale and foreign calls get typed errors."""

    ROUTE = '/improvement-activations'

    def serve(self, **deps):
        """A test client for the activation routes, wired with `deps`."""
        import fastapi
        import fastapi.testclient

        import improvement_activation_api as activation_api

        routes_app = fastapi.FastAPI()
        wiring = activation_api.ActivationApiDeps(activations=lambda: self.activations, **deps)
        activation_api.register(routes_app, wiring)
        return fastapi.testclient.TestClient(routes_app)

    def setUp(self):
        super().setUp()
        brains = {'brain': self.owner.brain_id, 'other': self.plan_case.f.other.brain_id}

        def resolve_brain(value):
            try:
                return brains[value]
            except KeyError:
                raise ValueError('unknown_brain') from None

        self.client = self.serve(resolve_brain=resolve_brain)

    def apply_body(self, agent, key, **extra):
        return {
            'candidate_id': self.candidate['candidate_id'],
            'agent_slug': agent,
            'event_key': key,
            **extra,
        }

    def post_apply(self, agent, key, path=ROUTE, client=None, **extra):
        return (client or self.client).post(path, json=self.apply_body(agent, key, **extra))

    def test_http_apply_list_revert_round_trip(self):
        created = self.post_apply(ACCOUNTANT, 'http-apply-0001')
        self.assertEqual(created.status_code, 200, created.text)
        activation = created.json()['activation']
        listing = self.client.get(self.ROUTE).json()
        ids = [row['activation_id'] for row in listing['activations']]
        self.assertEqual(ids, [activation['activation_id']])
        self.assertIn('claude_code', listing['coverage']['not_served'])
        revert_url = f'{self.ROUTE}/{activation["activation_id"]}/revert'

        def revert(generation, key):
            return self.client.post(
                revert_url, json={'expected_generation': generation, 'event_key': key}
            )

        self.assertEqual(revert(5, 'http-revert-stale').status_code, 409)
        reverted = revert(1, 'http-revert-0001')
        self.assertEqual(reverted.json()['activation']['state'], 'reverted')
        self.assertEqual(self.seen(ACCOUNTANT), self.canonical)

    def test_http_rejects_extra_fields_foreign_brain_and_unknown_agent(self):
        extra_field = self.post_apply(ACCOUNTANT, 'http-apply-extra', content_hash='0' * 64)
        self.assertEqual(extra_field.status_code, 422)
        unknown_agent = self.post_apply('khong-co', 'http-apply-unknown')
        self.assertEqual(unknown_agent.status_code, 422)
        cross_brain = self.post_apply(
            ACCOUNTANT, 'http-apply-foreign', path=f'{self.ROUTE}?brain=other'
        )
        self.assertIn(cross_brain.status_code, (403, 404))

    def test_http_writes_require_a_browser_session(self):
        import fastapi.responses

        def refuse_session(request):
            return fastapi.responses.JSONResponse({'ok': False}, status_code=403)

        sessionless = self.serve(
            resolve_brain=lambda value: self.owner.brain_id, owner_session=refuse_session
        )
        refused = self.post_apply(ACCOUNTANT, 'http-apply-token', client=sessionless)
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(self.activations.list(self.owner), [])
        self.assertEqual(sessionless.get(self.ROUTE).status_code, 200)

    def test_http_list_records_drift_suspension(self):
        self.apply()
        self.skill.write_bytes(self.canonical + b'\nOwner edit.\n')
        newest = self.client.get(self.ROUTE).json()['activations'][0]
        self.assertEqual((newest['state'], newest['reason']), ('suspended', 'canonical_changed'))


if __name__ == '__main__':
    unittest.main()
