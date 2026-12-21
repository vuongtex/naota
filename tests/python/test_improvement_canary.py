"""M3 canary: per-session arms, owner verdicts, suspension after two failures, the promotion gate
and grants.

The 7-day window is driven by a fake clock. This checks the rule technically and is never a live
canary: a real promotion takes real days and real verdicts from the owner.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import sqlite3
import time
import unittest
from contextlib import ExitStack, closing, contextmanager
from unittest import mock

import improvement_canary as canary
import improvement_store
import test_improvement_activation as activation_tests
import turn_context

ConflictError = improvement_store.ConflictError
IA = activation_tests.IA
DAY = 24 * 60 * 60
ACCOUNTANT = 'ke-toan'
SALES = 'ban-hang'
REPORT_ID = 'icr_' + '1' * 32
CANARY_TABLES = (
    'improvement_canaries',
    'improvement_canary_exposures',
    'improvement_canary_verdicts',
    'improvement_auto_scopes',
)
# Added by later schema versions; they go first when the store is taken back to version 11.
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


@contextmanager
def owner_turn(session, message, agent=ACCOUNTANT):
    """Run the block as a dashboard owner turn talking to one assistant."""
    turn = turn_context.make(
        'dashboard',
        la_chu=True,
        session_id=session,
        message_id=message,
        agent={'key': activation_tests.AGENTS[agent], 'slug': agent},
    )
    with ExitStack() as stack:
        stack.callback(turn_context.reset, turn_context.bind(turn))
        yield


def verdict_rows(prefix, arm, count):
    """`count` passing verdicts of `arm`, one per session named prefix0, prefix1 ..."""
    return [
        {'session_id': f'{prefix}{index}', 'message_id': 1, 'arm': arm, 'verdict': 'pass'}
        for index in range(count)
    ]


class PureCanaryTests(unittest.TestCase):
    def test_bucket_is_stable_and_allocation_bounds_the_arm(self):
        self.assertEqual(canary.bucket('salt', 's1'), canary.bucket('salt', 's1'))
        self.assertEqual(canary.arm(10, 'salt', ''), 'control')
        sessions = [f'session-{index}' for index in range(2000)]
        arms = [canary.arm(10, 'salt', session) for session in sessions]
        canary_share = arms.count('canary') / len(sessions)
        # 10 percent asked for; the hash split lands within a few points of it.
        self.assertGreater(canary_share, 0.06)
        self.assertLess(canary_share, 0.14)
        for bad in (0, 100, 10.0, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                canary.allocation(bad)

    def test_observation_needs_seven_days_and_ten_canary_verdicts(self):
        ten_passes = verdict_rows('s', 'canary', 10)

        def enough(rows, now):
            return canary.observation([], rows, started_at=0, now=now)['sufficient']

        self.assertFalse(enough(ten_passes, 6.9 * DAY))
        self.assertFalse(enough(ten_passes[:9], 30 * DAY))
        self.assertTrue(enough(ten_passes, 7 * DAY))
        self.assertFalse(enough(verdict_rows('c', 'control', 20), 30 * DAY))

    def test_pilot_conclusion_is_honest(self):
        def label(report, split):
            return canary.pilot_conclusion(report, split)['conclusion']

        def tally(win, loss, tie):
            return {'win': win, 'loss': loss, 'tie': tie, 'unknown': 0}

        qualified = {
            'mechanical_verdict': 'eligible',
            'complete': True,
            'pilot': {'numeric_gate': True},
            'outcomes': {'qualification': tally(6, 0, 14)},
            'statistics': {'p_value': 0.015625},
        }
        self.assertEqual(label(qualified, 'final'), 'improved_in_scope')
        tuning_only = {**qualified, 'outcomes': {'tuning': tally(3, 0, 3)}}
        self.assertEqual(label(tuning_only, 'tuning'), 'insufficient_evidence')
        ties = {
            'mechanical_verdict': 'inconclusive',
            'complete': True,
            'outcomes': {'tuning': tally(0, 0, 6)},
        }
        self.assertEqual(label(ties, 'tuning'), 'equivalent')
        rejected = {**ties, 'mechanical_verdict': 'rejected'}
        self.assertEqual(label(rejected, 'tuning'), 'worse')
        _low, high = canary.wilson(5, 5)
        self.assertEqual(high, 1.0)
        self.assertIsNone(canary.wilson(0, 0))


class CanaryBase(activation_tests.ActivationBase):
    def setUp(self):
        super().setUp()
        # A clock the tests move by hand; both services read the same value.
        self.now = [1_000_000.0]

        def fake_clock():
            return self.now[0]

        self.activations.clock = fake_clock
        self.canaries = canary.Canaries(self.activations, clock=fake_clock)

    def advance(self, days):
        self.now[0] += days * DAY

    def start(self, allocation=50, key='canary-start'):
        return self.activations.apply(
            self.owner,
            self.candidate['candidate_id'],
            ACCOUNTANT,
            event_key=key,
            allocation_pct=allocation,
        )

    def rows(self, sql, params=()):
        with closing(sqlite3.connect(self.store.path)) as db:
            return db.execute(sql, params).fetchall()

    def canary_salt(self, activation_id):
        found = self.rows(
            'SELECT salt FROM improvement_canaries WHERE activation_id=?', (activation_id,)
        )
        return found[0][0]

    def sessions(self, activation, wanted, count=1):
        """The first `count` made-up conversation ids that the canary puts in the `wanted` arm."""
        salt = self.canary_salt(activation['activation_id'])
        allocation = activation['canary']['allocation_pct']
        names = (f'conv-{index}' for index in range(10_000))
        matching = [name for name in names if canary.arm(allocation, salt, name) == wanted]
        if len(matching) < count:
            raise AssertionError('no session in arm')
        return matching[:count]

    def first_session(self, running, arm):
        return self.sessions(running, arm)[0]

    def read(self, session, message=1, agent=ACCOUNTANT):
        with owner_turn(session, message, agent):
            return IA.effective_skill_asset(self.root, self.slug).content

    def exposures(self):
        return self.rows(
            'SELECT session_id,message_id,arm FROM improvement_canary_exposures ORDER BY session_id,message_id'
        )

    def candidate_row(self):
        sql = 'SELECT * FROM improvement_skill_candidates WHERE id=?'
        with closing(self.store._conn()) as db:
            return db.execute(sql, (self.candidate['candidate_id'],)).fetchone()


class CanaryTests(CanaryBase):
    def verdict(self, running, conversation, verdict, message=1, key=None):
        event_key = key or f'verdict-{conversation}-{message}-{verdict}'
        return self.canaries.verdict(
            self.owner,
            running['activation_id'],
            conversation,
            message,
            verdict,
            event_key=event_key,
        )

    def promote(self, running, generation, key):
        return self.canaries.promote(
            self.owner, running['activation_id'], expected_generation=generation, event_key=key
        )

    def pass_ten_canary_sessions(self, running):
        for conversation in self.sessions(running, 'canary', 10):
            self.read(conversation)
            self.verdict(running, conversation, 'pass')

    def revert(self, running, key):
        self.activations.revert(
            self.owner, running['activation_id'], expected_generation=1, event_key=key
        )

    def test_session_arm_is_pinned_and_both_arms_are_recorded_once(self):
        running = self.start()
        self.assertEqual(running['canary']['state'], 'canary')
        in_canary = self.first_session(running, 'canary')
        in_control = self.first_session(running, 'control')
        for _again in range(3):
            self.assertEqual(self.read(in_canary), self.overlay())
            self.assertEqual(self.read(in_control), self.canonical)
        both = [(in_canary, 1, 'canary'), (in_control, 1, 'control')]
        self.assertEqual(sorted(self.exposures()), sorted(both))
        self.read(in_canary, message=2)
        exposure_count = len(self.exposures())
        self.assertEqual(exposure_count, 3)
        # A different assistant never takes part in this canary.
        self.assertEqual(self.read(in_canary, agent=SALES), self.canonical)
        self.assertEqual(len(self.exposures()), exposure_count)

    def test_verdict_requires_an_exposure_and_is_recorded_once(self):
        running = self.start()
        conversation = self.first_session(running, 'canary')
        with self.assertRaises(PermissionError):
            self.verdict(running, conversation, 'pass')
        self.read(conversation)
        stored = self.verdict(running, conversation, 'pass')
        self.assertEqual(stored['arm'], 'canary')
        self.assertEqual(self.verdict(running, conversation, 'pass'), stored)
        with self.assertRaisesRegex(ConflictError, 'recorded'):
            self.verdict(running, conversation, 'fail', key='second-verdict')

    def test_two_failing_canary_sessions_suspend_and_control_failures_do_not(self):
        running = self.start()

        def fail_after_read(conversation):
            self.read(conversation)
            return self.verdict(running, conversation, 'fail')['suspended']

        first, second = self.sessions(running, 'canary', 2)
        for conversation in self.sessions(running, 'control', 3):
            self.assertFalse(fail_after_read(conversation))
        self.assertFalse(fail_after_read(first))
        self.assertTrue(fail_after_read(second))
        latest = self.activations.list(self.owner)[0]
        self.assertEqual((latest['state'], latest['reason']), ('suspended', 'canary_regression'))
        self.assertEqual(latest['canary']['state'], 'ended')
        self.assertEqual(self.read(first, message=9), self.canonical)

    def test_promotion_needs_the_full_window_then_serves_everyone(self):
        running = self.start()
        in_control = self.first_session(running, 'control')
        self.pass_ten_canary_sessions(running)
        generation = self.canaries.summary(self.owner, running['activation_id'])['generation']
        with self.assertRaisesRegex(PermissionError, 'insufficient'):
            self.promote(running, generation, 'promote-early')
        self.advance(7)
        with self.assertRaisesRegex(ConflictError, 'stale'):
            self.promote(running, generation + 5, 'promote-stale')
        result = self.promote(running, generation, 'promote-after-window')
        self.assertEqual(result['state'], 'promoted')
        self.assertEqual(self.read(in_control, message=5), self.overlay())

    def test_promotion_refuses_after_the_owner_edited_the_skill(self):
        running = self.start()
        self.pass_ten_canary_sessions(running)
        self.advance(8)
        self.skill.write_bytes(self.canonical + b'\nOwner edit during canary.\n')
        with self.assertRaises(ConflictError):
            self.promote(running, 1, 'promote-drift')

    def test_unjudgeable_turns_fail_closed_to_control(self):
        running = self.start()
        in_canary = self.first_session(running, 'canary')
        # Follow-up steering turns have no message id.
        self.assertEqual(self.read(in_canary, message=0), self.canonical)
        self.assertEqual(self.read('', message=3), self.canonical)
        with owner_turn(in_canary, 4), IA.cli_transport():
            over_cli = IA.effective_skill_asset(self.root, self.slug)
            self.assertEqual(over_cli.content, self.canonical)
        self.assertEqual(self.exposures(), [])

    def test_exposure_rides_the_callers_open_transaction(self):
        running = self.start()
        in_canary = self.first_session(running, 'canary')
        with owner_turn(in_canary, 7):
            started = time.monotonic()
            with self.store._Tx(self.store) as tx:
                asset = IA.effective_skill_asset(self.root, self.slug, connection=tx)
            # Writing the exposure on the open transaction must not wait for a second lock.
            self.assertLess(time.monotonic() - started, 2.0)
        self.assertEqual(asset.content, self.overlay())
        self.assertEqual(self.exposures(), [(in_canary, 7, 'canary')])

    def test_lost_exposure_never_serves_the_candidate(self):
        running = self.start()
        in_canary = self.first_session(running, 'canary')
        with closing(sqlite3.connect(self.store.path, timeout=5)) as blocker:
            # Another writer holds the lock, so the exposure cannot be written down.
            blocker.execute('BEGIN IMMEDIATE')
            with ExitStack() as cleanup:
                cleanup.callback(blocker.rollback)
                self.assertEqual(self.read(in_canary, message=8), self.canonical)
        self.assertEqual(self.exposures(), [])

    def test_verdicts_only_while_the_canary_runs(self):
        running = self.start()
        conversation = self.first_session(running, 'canary')
        self.read(conversation)
        self.revert(running, 'revert-before-verdict')
        with self.assertRaisesRegex(ConflictError, 'not_running'):
            self.verdict(running, conversation, 'pass')

    def test_promotion_rechecks_the_skill_inside_the_transaction(self):
        running = self.start()
        self.pass_ten_canary_sessions(running)
        self.advance(8)
        read_skill = activation_tests.SR.read_skill_asset
        calls = []

        def read_then_edit_once(*args, **kwargs):
            result = read_skill(*args, **kwargs)
            calls.append(None)
            if len(calls) == 1:
                late_edit = b'\nEdited between the read and the transaction.\n'
                self.skill.write_bytes(self.canonical + late_edit)
            return result

        racing = mock.patch.object(
            activation_tests.SR, 'read_skill_asset', side_effect=read_then_edit_once
        )
        with racing, self.assertRaisesRegex(ConflictError, 'basis_changed'):
            self.promote(running, 1, 'promote-race')

    def test_grant_opens_nothing_when_the_assistant_identity_changed(self):
        target = self.candidate['target_id']
        self.canaries.grant(self.owner, target, ACCOUNTANT, 10, event_key='grant-identity')
        row = self.candidate_row()

        def key_after_recreation(brain, slug):
            return 'agent-recreated-2' if slug == ACCOUNTANT else ''

        self.activations.agent_key = key_after_recreation
        skipped = self.canaries.open_granted(self.owner, row)
        self.assertEqual(skipped[0]['skipped'], 'auto_scope_identity_changed')
        self.assertEqual(self.activations.list(self.owner), [])

    def test_revert_ends_the_canary(self):
        running = self.start()
        self.revert(running, 'revert-canary')
        state = self.canaries.summary(self.owner, running['activation_id'])['state']
        self.assertEqual(state, 'ended')

    def test_grants_open_canaries_only_for_qualified_candidates(self):
        target = self.candidate['target_id']
        grant = self.canaries.grant(self.owner, target, ACCOUNTANT, 10, event_key='grant-auto')
        with self.assertRaisesRegex(ConflictError, 'exists'):
            self.canaries.grant(self.owner, target, ACCOUNTANT, 20, event_key='grant-again')
        row = self.candidate_row()
        unknown_report = 'icr_' + '0' * 32
        self.assertEqual(self.canaries.auto_apply_for_report(self.owner, unknown_report), [])
        first_open = self.canaries.open_granted(self.owner, row)
        self.assertEqual(first_open[0]['canary']['allocation_pct'], 10)
        # Opening again with the same key replays the first result.
        replay = self.canaries.open_granted(self.owner, row)
        self.assertEqual(replay[0]['state'], 'active')
        self.canaries.revoke_grant(
            self.owner, grant['grant_id'], expected_generation=1, event_key='revoke-auto'
        )
        after_revoke = self.canaries.open_granted(self.owner, row)
        self.assertEqual(after_revoke, [])
        # A canary the grant opened before it was revoked keeps running (spec 18.2).
        self.assertEqual(self.activations.list(self.owner)[0]['state'], 'active')

    def test_schema_twelve_from_eleven_adds_tables_once(self):
        import improvement_canary_schema as canary_schema

        def kind_of(name):
            if name in CANARY_TABLES:
                return 'TABLE'
            return 'INDEX' if name.endswith('_live') else 'TRIGGER'

        improvement_store.ensure(self.store)
        with self.store._Tx(self.store) as tx:
            for table in LATER_TABLES:
                tx.execute(f'DROP TABLE IF EXISTS {table}')
            for name in reversed(canary_schema._NAMES):
                tx.execute(f'DROP {kind_of(name)} IF EXISTS {name}')
            tx.execute('UPDATE improvement_schema SET version=11 WHERE id=1')
        improvement_store.ensure(self.store)
        upgraded = improvement_store._schema_version(self.store)
        self.assertEqual(upgraded, improvement_store.SCHEMA_VERSION)
        backup_glob = self.store.path.name + '.pre-improvement-m3-canaries.bak'
        made = list(self.store.path.parent.glob(backup_glob))
        self.assertEqual(len(made), 1)
        with closing(sqlite3.connect(made[0])) as backup:
            (version,) = backup.execute('SELECT version FROM improvement_schema').fetchone()
            self.assertEqual(version, 11)
        second_backup = AssertionError('no second backup')
        with mock.patch.object(self.store, '_backup_before', side_effect=second_backup):
            improvement_store.ensure(self.store)


class CanaryApiTests(CanaryBase):
    """The owner routes on top of the same service; writes need a browser session."""

    def client(self, denied=False):
        import fastapi
        import fastapi.responses
        import fastapi.testclient

        import improvement_activation_api as activation_api

        def no_session(request):
            return fastapi.responses.JSONResponse({'ok': False}, status_code=403)

        def signed_in(request):
            return None

        routes_app = fastapi.FastAPI()
        activation_api.register(
            routes_app,
            activation_api.ActivationApiDeps(
                activations=lambda: self.activations,
                resolve_brain=lambda value: self.owner.brain_id,
                canaries=lambda: self.canaries,
                owner_session=no_session if denied else signed_in,
            ),
        )
        return fastapi.testclient.TestClient(routes_app)

    def apply_body(self, agent, allocation, key):
        return {
            'candidate_id': self.candidate['candidate_id'],
            'agent_slug': agent,
            'allocation_pct': allocation,
            'event_key': key,
        }

    def grant_body(self, agent, key):
        return {
            'target_id': self.candidate['target_id'],
            'agent_slug': agent,
            'allocation_pct': 10,
            'event_key': key,
        }

    def test_http_canary_apply_summary_verdict_and_grants(self):
        api = self.client()

        def apply(agent, allocation, key):
            return api.post(
                '/improvement-activations', json=self.apply_body(agent, allocation, key)
            )

        running = apply(ACCOUNTANT, 50, 'http-canary-apply').json()['activation']
        self.assertEqual(running['canary']['allocation_pct'], 50)
        base_url = f'/improvement-canaries/{running["activation_id"]}'
        conversation = self.first_session(running, 'canary')
        self.read(conversation)
        overview = api.get(base_url).json()['canary']
        self.assertEqual(overview['exposures'][0]['session_id'], conversation)
        self.assertFalse(overview['observation']['sufficient'])
        verdict = {
            'session_id': conversation,
            'message_id': 1,
            'verdict': 'pass',
            'event_key': 'http-canary-verdict',
        }
        saved = api.post(f'{base_url}/verdicts', json=verdict)
        self.assertEqual(saved.json()['verdict']['arm'], 'canary')
        early = api.post(
            f'{base_url}/promote',
            json={'expected_generation': 1, 'event_key': 'http-canary-promote'},
        )
        self.assertEqual(early.status_code, 403)
        full_allocation = apply(SALES, 100, 'http-canary-bad')
        self.assertEqual(full_allocation.status_code, 422)
        granted = api.post('/improvement-auto-scopes', json=self.grant_body(SALES, 'http-grant'))
        grant = granted.json()['grant']
        grants = api.get('/improvement-auto-scopes').json()['grants']
        self.assertEqual(grants[0]['grant_id'], grant['grant_id'])
        revoked = api.post(
            f'/improvement-auto-scopes/{grant["grant_id"]}/revoke',
            json={'expected_generation': 1, 'event_key': 'http-grant-revoke'},
        )
        self.assertEqual(revoked.json()['grant']['status'], 'revoked')

    def test_http_canary_writes_need_browser_session(self):
        running = self.start()
        api = self.client(denied=True)
        promote = api.post(
            f'/improvement-canaries/{running["activation_id"]}/promote',
            json={'expected_generation': 1, 'event_key': 'denied-promote'},
        )
        self.assertEqual(promote.status_code, 403)
        grant = api.post(
            '/improvement-auto-scopes', json=self.grant_body(ACCOUNTANT, 'denied-grant')
        )
        self.assertEqual(grant.status_code, 403)
        self.assertEqual(self.canaries.grants(self.owner), [])


class AfterReportHookTests(unittest.TestCase):
    def test_report_publication_calls_hook_and_survives_its_failure(self):
        import fastapi
        import fastapi.testclient

        import improvement_experiment_api as experiment_api
        import improvement_experiment_service

        stub = object.__new__(improvement_experiment_service.ExperimentService)
        stub.control = mock.AsyncMock(return_value={'report_id': REPORT_ID, 'complete': True})
        calls = []

        def broken_hook(principal, report_id):
            calls.append((principal.brain_id, report_id))
            raise RuntimeError('canary store down')

        routes_app = fastapi.FastAPI()
        experiment_api.register(
            routes_app,
            experiment_api.ExperimentApiDeps(
                read_store=lambda: None,
                resolve_brain=lambda value: 'brain-root',
                owner_session=lambda request: None,
                service=lambda: stub,
                after_report=broken_hook,
            ),
        )
        payload = {
            'comparison_id': 'cmp-1',
            'expected_generation': 1,
            'event_key': 'report-hook-key',
        }
        reply = fastapi.testclient.TestClient(routes_app).post(
            '/improvement-experiments/exp-1/report', json=payload
        )
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.json()['result']['report_id'], REPORT_ID)
        self.assertEqual(calls, [('brain-root', REPORT_ID)])


if __name__ == '__main__':
    unittest.main()
