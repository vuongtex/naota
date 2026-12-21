"""A version 3 preparation pushed through the real trial runner, storage and usage ledger.

The worker is the only fake part. It plays back a fixed series of protocol packets, so each
assertion here tests NAOTA's own lifetime, refund and result bookkeeping.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import hashlib
import subprocess
import threading
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

import test_improvement_preparation as preparation_base
from test_improvement_experiment_execution import _REAL_POPEN, _REAL_RUN, _acl_only
import improvement_store as store_module
import improvement_evaluation as evaluation
import usage_store as US
import usage_index as UI
from agent_ledger import CallLedger
from improvement_trial_runner import TrialRunner
from improvement_trial_tasks import TrialTasks
from improvement_trial_views import read_trial

PLAN_ID = 'association-experiment'
CAPABILITY = 'c' * 64
SESSION = 'synthetic-preparation'
INCOMPLETE_RECEIPT = {'label': 'synthetic-incomplete'}
ARTIFACT_TEXT = '{"value":"synthetic preparation baseline"}\r\n'
WAIT = 10
COMPLETE_KEY = 'owner-complete-baseline-preparation'


def _usage_redirects(state_dir):
    """Each usage-ledger global, sent to a folder private to one test."""
    events_file = state_dir / 'events.jsonl'
    return (
        (US, '_PATH', state_dir / 'usage.json'),
        (US, '_EVENTS_PATH', events_file),
        (US, '_TELEMETRY_ERRORS', {}),
        (UI, '_EVENTS_PATH', events_file),
        (UI, 'DB_PATH', state_dir / 'index.db'),
        (UI, '_claude_dir', lambda: str(state_dir / 'empty-native')),
        (UI, '_codex_dir', lambda: str(state_dir / 'empty-codex')),
    )


def _acl_guard(real):
    """Pass only the Windows ACL commands on to the genuine subprocess function."""

    def acl_commands_only(*args, **kwargs):
        return _acl_only(real, *args, **kwargs)

    return acl_commands_only


def _engine_events(model):
    """Engine part of the scripted run: init, a usage sample, the artifact, a receipt, done."""
    token_usage = {
        'cache_read_input_tokens': 0,
        'cache_creation_input_tokens': 0,
        'input_tokens': 3,
        'output_tokens': 2,
    }
    init = {'type': 'native_system', 'subtype': 'init', 'data': {'session_id': SESSION}}
    observation = {
        'type': 'observation',
        'model': model,
        'message_id': f'{SESSION}-request',
        'session_id': SESSION,
        'usage': token_usage,
    }
    artifact = {
        'type': 'artifact',
        'content': ARTIFACT_TEXT,
        'hash': hashlib.sha256(ARTIFACT_TEXT.encode()).hexdigest(),
    }
    receipt = {
        'type': 'installation_receipt',
        'receipt': dict(INCOMPLETE_RECEIPT),
        'hash': store_module._hash(INCOMPLETE_RECEIPT),
    }
    terminal = {
        'type': 'terminal',
        'subtype': 'success',
        'is_error': False,
        'artifact_status': 'observed',
    }
    return [init, observation, artifact, receipt, terminal]


class PreparationExecutionTests(unittest.IsolatedAsyncioTestCase):
    # Other test classes borrow setUp and factory, so both may use only module-level helpers
    # and attributes they assign themselves.
    def setUp(self, repeat_policy='feasibility'):
        preparation = preparation_base.PreparationTests()
        preparation.setUp(repeat_policy=repeat_policy)
        self.addCleanup(preparation.doCleanups)
        self.f = preparation
        self.owner = preparation.owner
        self.assets = preparation.assets
        self.host = preparation.host
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        usage_dir = preparation.f.f.root / 'preparation-usage'
        usage_dir.mkdir()
        for module, attribute, value in _usage_redirects(usage_dir):
            self.stack.enter_context(patch.object(module, attribute, value))
        self.stack.enter_context(patch('subprocess.run', side_effect=_acl_guard(_REAL_RUN)))
        self.stack.enter_context(patch('subprocess.Popen', side_effect=_acl_guard(_REAL_POPEN)))
        preparation.freeze()
        self.admitted = preparation.admit()
        self.trials = preparation.service().trials
        self.closed = False
        self.starts = 0

    def factory(self, pin, *, workspace_root, before_engine_start):
        case = self

        class ScriptedWorker:
            def verify(self):
                return {'supported': True, 'capability_hash': CAPABILITY}

            async def execute(self, native_request, workspace):
                attempt_ids = {key: workspace[key] for key in ('trial_id', 'attempt', 'input_hash')}

                def packet(sequence, kind, **body):
                    return {
                        'version': 1,
                        'sequence': sequence,
                        'type': kind,
                        **attempt_ids,
                        **body,
                    }

                try:
                    case.workspace_path = Path(workspace['path'])
                    validated = case.trials.workspace.validate(workspace)
                    skill_bytes = case.f.f.f.skill.read_bytes()
                    case.assertEqual(validated['assets'][0]['content'].encode(), skill_bytes)
                    yield packet(1, 'worker_ready', capability_hash=CAPABILITY)
                    if getattr(case, 'pause_before_start', False):
                        case.start_entered.set()
                        await case.start_release.wait()
                    await before_engine_start()
                    case.starts += 1
                    # By the time the engine is asked to start, the ledger shows engine_at.
                    current = case.trials.get(case.owner, case.admitted.trial_id)
                    call_id = current['attempts'][0]['call_id']
                    case.assertIsNotNone(CallLedger(case.assets.store).get(call_id)['engine_at'])
                    yield packet(2, 'engine_start_requested')
                    events = _engine_events(pin['model'])
                    for sequence, event in enumerate(events, start=3):
                        yield packet(sequence, 'engine_event', event=event)
                    yield packet(8, 'worker_complete', fixture_events=[], tool_denials=[])
                finally:
                    case.closed = True

        return ScriptedWorker()

    def trial_runner(self):
        return TrialRunner(
            self.trials,
            context_loader=self.host.context_loader,
            live_guard=self.host.live_guard,
            adapter_factory=self.factory,
        )

    def stop_plan(self, event_key, generation):
        self.f.plans.records.begin_stop(
            self.owner,
            PLAN_ID,
            kind='cancelled',
            reason='owner_requested',
            expected_generation=generation,
            event_key=event_key,
        )

    def scalar(self, sql, *params):
        with closing(self.assets.store._conn()) as db:
            return db.execute(sql, params).fetchone()[0]

    def first_call(self, outcome):
        return CallLedger(self.assets.store).get(outcome['attempts'][0]['call_id'])

    def run_admitted(self, trial_runner):
        return trial_runner.run(self.owner, self.admitted.trial_id)

    async def test_real_preparation_result_keeps_exact_lineage_unknowns_and_cold_history(self):
        trial_runner = self.trial_runner()
        trial_id = self.admitted.trial_id
        outcome = await self.run_admitted(trial_runner)
        self.assertEqual(outcome['status'], 'completed', outcome)
        self.assertTrue(self.closed)

        stored = outcome['result']
        lineage = self.admitted.request['preparation']
        self.assertEqual(stored['version'], 3)
        self.assertEqual(stored['request_hash'], store_module._hash(self.admitted.request))
        self.assertEqual(stored['preparation_lineage'], lineage)
        self.assertNotIn('experiment_lineage', stored)
        mandatory_ids = {check['id'] for check in stored['mandatory']}
        self.assertNotIn('execution_records', mandatory_ids)
        self.assertIn(stored['verdict'], ('unknown', 'fail'))
        tokens = stored['usage']
        self.assertEqual((tokens['tokens_in'], tokens['tokens_out']), (3, 2))
        self.assertIsNone(tokens['requests'])
        self.assertEqual(tokens['coverage']['status'], 'partial')

        # Running again replays what was stored; the engine is not started a second time.
        replayed = await self.run_admitted(trial_runner)
        self.assertEqual(replayed['result'], stored)
        self.assertEqual(self.starts, 1)

        preparation = self.f.service()
        self.assertTrue(
            callable(getattr(preparation, 'complete', None)),
            'Actual preparation completion is absent',
        )

        def complete():
            return preparation.complete(
                self.owner, PLAN_ID, expected_generation=2, event_key=COMPLETE_KEY
            )

        # While someone else holds the brain, completion has to wait its turn.
        brain_lock = self.trials.workspace.acquire_brain_execution(self.owner.brain_id)
        self.assertIsNotNone(brain_lock)
        try:
            with self.assertRaises(store_module.ConflictError):
                await asyncio.to_thread(complete)
        finally:
            brain_lock.close()
        sealed = await asyncio.to_thread(complete)
        self.assertEqual((sealed['phase'], sealed['generation']), ('proposing', 3))
        result_refs = sealed['result_refs']
        self.assertEqual(len(result_refs), 1)
        self.assertEqual(result_refs[0]['trial_id'], trial_id)
        self.assertEqual(result_refs[0]['result_hash'], store_module._hash(stored))

        # After a stop, replaying completion is answered from the ledger, not the blob.
        self.stop_plan('stop-after-preparation-result', 3)
        blocked_read = AssertionError('Completion replay cannot decrypt')
        with patch.object(self.assets.blobs, 'read', side_effect=blocked_read):
            self.assertEqual(complete(), sealed)
        self.assertEqual(self.trials.read_result(self.owner, trial_id, 1), stored)
        trial_view = read_trial(self.assets, self.owner, trial_id)
        self.assertEqual(trial_view['preparation_lineage'], lineage)
        from improvement_private_review import PrivateReview

        private_review = PrivateReview(
            self.assets,
            pack_state_dir=self.f.f.f.root / 'packs',
            fixture_observer=self.host.fixture_observer,
        )
        self.assertTrue(private_review.artifact(self.owner, trial_id, 1))

    async def test_stop_before_engine_marker_refunds_actual_preparation_without_query(self):
        self.pause_before_start = True
        self.start_entered = asyncio.Event()
        self.start_release = asyncio.Event()
        pending = asyncio.create_task(self.run_admitted(self.trial_runner()))
        try:
            await asyncio.wait_for(self.start_entered.wait(), WAIT)
            await asyncio.to_thread(self.stop_plan, 'stop-before-preparation-marker', 2)
        finally:
            self.start_release.set()
        outcome = await asyncio.wait_for(pending, WAIT)
        self.assertEqual(outcome['status'], 'not_run', outcome)
        self.assertEqual(self.starts, 0)
        self.assertTrue(self.closed)
        call = self.first_call(outcome)
        self.assertEqual(call['status'], 'refunded')
        self.assertIsNone(call['engine_at'])
        self.assertFalse(self.workspace_path.exists())

    async def test_stop_during_real_checker_prevents_late_preparation_result(self):
        trial_runner = self.trial_runner()
        event_loop = asyncio.get_running_loop()
        checker_entered = asyncio.Event()
        checker_may_finish = threading.Event()
        genuine_evaluate = evaluation.evaluate_trial

        def held_checker(*args, **kwargs):
            event_loop.call_soon_threadsafe(checker_entered.set)
            if checker_may_finish.wait(WAIT):
                return genuine_evaluate(*args, **kwargs)
            raise AssertionError('Synthetic checker not released')

        with patch.object(evaluation, 'evaluate_trial', side_effect=held_checker):
            pending = asyncio.create_task(self.run_admitted(trial_runner))
            try:
                await asyncio.wait_for(checker_entered.wait(), WAIT)
                await asyncio.to_thread(self.stop_plan, 'stop-during-preparation-checker', 2)
            finally:
                checker_may_finish.set()
            outcome = await asyncio.wait_for(pending, WAIT)
        self.assertEqual(outcome['status'], 'unknown', outcome)
        self.assertIsNone(outcome['result'])
        self.assertEqual(self.starts, 1)
        self.assertTrue(self.closed)
        self.assertEqual(self.first_call(outcome)['status'], 'interrupted')
        self.assertFalse(self.workspace_path.exists())
        saved_results = self.scalar(
            'SELECT count(*) FROM improvement_trial_results WHERE trial_id=?',
            self.admitted.trial_id,
        )
        self.assertEqual(saved_results, 0)

    async def test_existing_dispatcher_owns_the_exact_preparation_admission_without_second_call(
        self,
    ):
        trial_runner = self.trial_runner()
        dispatcher = TrialTasks(self.trials, trial_runner)
        admitted = self.admitted
        try:
            await dispatcher.start(
                self.owner, admitted.request, event_key=admitted.reserve_event_key
            )
            running = dispatcher._tasks.get((self.owner.brain_id, admitted.trial_id))
            if running is not None:
                await asyncio.wait_for(asyncio.shield(running[1]), WAIT)
            outcome = await trial_runner._response(self.owner, admitted.trial_id)
            self.assertEqual(outcome['status'], 'completed', outcome)
            self.assertEqual(outcome['result']['version'], 3)
            self.assertEqual(self.starts, 1)
            self.assertTrue(self.closed)
            self.assertEqual(self.scalar('SELECT count(*) FROM agent_calls'), 1)
            self.assertEqual(self.scalar('SELECT count(*) FROM improvement_trials'), 1)
        finally:
            await dispatcher.close()


if __name__ == '__main__':
    unittest.main()
