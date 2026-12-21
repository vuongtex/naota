"""A version-2 baseline trial, followed from admission all the way to its stored result.

All the machinery is real: the trial runner, the throwaway workspace, encryption and usage
accounting. Only the engine is fake; its packets come from a fixed script.

Other test files reuse this module as a fixture. They instantiate ``ExperimentExecutionTests``
themselves and import ``_acl_only``, ``_REAL_RUN`` and ``_REAL_POPEN``; they also read the
attributes ``h``, ``owner``, ``assets``, ``host``, ``stack``, ``trials``, ``trial``,
``executed``, ``closed``, ``factory`` and ``workspace_path``. None of those may be renamed.
"""

import _paths  # noqa: F401  - puts server/ on sys.path before the imports below

import asyncio
import hashlib
import subprocess
import threading
import unittest
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

import improvement_evaluation
import improvement_store
import test_improvement_experiment_lineage as lineage_fixture
import usage_index
import usage_store
from agent_ledger import CallLedger
from improvement_claude import ClaudeTrialAdapter
from improvement_experiment_admission import ExperimentAdmission
from improvement_private_review import PrivateReview
from improvement_trial_runner import TrialRunner
from improvement_trials import TrialStore

# Grabbed when the module loads, before any test patches them, so the guard can still reach
# the real functions.
_REAL_RUN = subprocess.run
_REAL_POPEN = subprocess.Popen

EXPERIMENT = 'association-experiment'
CAPABILITY_HASH = 'd' * 64
CAPABILITY = {'supported': True, 'capability_hash': CAPABILITY_HASH}
ACL_PROGRAMS = frozenset({'whoami', 'whoami.exe', 'icacls', 'icacls.exe'})
SESSION_ID = 'synthetic-b-execution'
ARTIFACT_TEXT = '{"value":"synthetic baseline"}\r\n'
RESULT_SQL = 'SELECT COUNT(*) FROM improvement_trial_results WHERE trial_id=?'


def _acl_only(initial, command, *args, **kwargs):
    """Let only the workspace permission tools through to ``initial``; anything else fails."""
    if Path(command[0]).name.lower() not in ACL_PROGRAMS:
        raise AssertionError('Only disposable workspace ACL metadata commands are permitted')
    return initial(command, *args, **kwargs)


def engine_script(model):
    """Events of one brief engine run that succeeds but whose install cannot be confirmed."""
    usage = {
        'input_tokens': 3,
        'output_tokens': 2,
        'cache_read_input_tokens': 0,
        'cache_creation_input_tokens': 0,
    }
    receipt = {'label': 'synthetic-incomplete'}
    return [
        {'type': 'native_system', 'subtype': 'init', 'data': {'session_id': SESSION_ID}},
        {
            'type': 'observation',
            'model': model,
            'message_id': 'synthetic-b-request',
            'session_id': SESSION_ID,
            'usage': usage,
        },
        {
            'type': 'artifact',
            'content': ARTIFACT_TEXT,
            'hash': hashlib.sha256(ARTIFACT_TEXT.encode()).hexdigest(),
        },
        {
            'type': 'installation_receipt',
            'receipt': receipt,
            'hash': improvement_store._hash(receipt),
        },
        {
            'type': 'terminal',
            'subtype': 'success',
            'is_error': False,
            'artifact_status': 'observed',
        },
    ]


class ScriptedAdapter:
    """Takes the place of the native adapter: inspects the workspace, then plays the script."""

    def __init__(self, case, model, before_engine_start):
        self.case = case
        self.model = model
        self.before_engine_start = before_engine_start

    def verify(self):
        return dict(CAPABILITY)

    async def execute(self, request, workspace):
        case = self.case
        case.executed += 1
        identity = {key: workspace[key] for key in ('trial_id', 'attempt', 'input_hash')}

        def framed(sequence, kind, **fields):
            return {'version': 1, 'sequence': sequence, 'type': kind, **identity, **fields}

        try:
            case.workspace_path = Path(workspace['path'])
            self.check_workspace(case.trials.workspace.validate(workspace))
            yield framed(1, 'worker_ready', capability_hash=CAPABILITY_HASH)

            await self.before_engine_start()
            await self.check_request_saved(request['trial_id'])
            yield framed(2, 'engine_start_requested')

            for sequence, event in enumerate(engine_script(self.model), start=3):
                yield framed(sequence, 'engine_event', event=event)
            yield framed(8, 'worker_complete', fixture_events=[], tool_denials=[])
        finally:
            case.closed = True

    def check_workspace(self, manifest):
        case = self.case
        skill_bytes = case.skill_fixture.skill.read_bytes()
        case.assertEqual(manifest['assets'][0]['content'].encode(), skill_bytes)
        case.assertEqual(manifest['bundle_hash'], case.h.value['base_bundle_hash'])

    async def check_request_saved(self, trial_id):
        """By engine start the runner must already have stored the request and opened a call."""
        case = self.case
        stored = await asyncio.to_thread(case.trials.get, case.owner, trial_id)
        case.assertEqual(stored['request']['version'], 2)
        case.assertEqual(stored['request']['lineage'], case.h.request['lineage'])
        call = CallLedger(case.assets.store).get(stored['attempts'][0]['call_id'])
        case.assertIsNotNone(call['engine_at'])


class ExperimentExecutionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        lineage = lineage_fixture.LineageTests()
        lineage.setUp()
        self.addCleanup(lineage.doCleanups)
        self.h = lineage
        self.owner = lineage.owner
        self.assets = lineage.assets
        self.host = lineage.h.host
        self.skill_fixture = lineage.h.f
        patches = ExitStack()
        self.stack = patches
        self.addCleanup(patches.close)
        self.isolate_usage_state(self.skill_fixture.root / 'usage-state')
        self.block_non_acl_commands()

        self.trials = TrialStore(lineage.assets)
        admission = ExperimentAdmission(lineage.h.plans())
        with patch.object(ClaudeTrialAdapter, 'verify', return_value=CAPABILITY):
            admitted = admission.admit(
                lineage.owner,
                EXPERIMENT,
                lineage.comparison['id'],
                lineage.request['lineage']['cell_position'],
                expected_generation=lineage.frozen['generation'],
                event_key='e2e-admit-baseline-v2',
            )
        lineage.request = admitted.request
        self.trial = self.trials.get(lineage.owner, admitted.trial_id)
        self.executed = 0
        self.closed = False

    def isolate_usage_state(self, folder):
        """Send every usage file and native-log lookup into a new folder owned by this test."""
        folder.mkdir()
        events_file = folder / 'usage-events.jsonl'
        replacements = (
            (usage_store, '_PATH', folder / 'usage.json'),
            (usage_store, '_EVENTS_PATH', events_file),
            (usage_store, '_TELEMETRY_ERRORS', {}),
            (usage_index, '_EVENTS_PATH', events_file),
            (usage_index, 'DB_PATH', folder / 'usage_index.db'),
            (usage_index, '_claude_dir', lambda: str(folder / 'empty-native')),
            (usage_index, '_codex_dir', lambda: str(folder / 'empty-codex')),
        )
        for module, attribute, value in replacements:
            self.stack.enter_context(patch.object(module, attribute, value))

    def block_non_acl_commands(self):
        for target, real in (('subprocess.run', _REAL_RUN), ('subprocess.Popen', _REAL_POPEN)):
            self.stack.enter_context(patch(target, side_effect=self.acl_guard(real)))

    @staticmethod
    def acl_guard(real):
        return lambda *args, **kwargs: _acl_only(real, *args, **kwargs)

    def new_runner(self):
        return TrialRunner(
            self.trials,
            context_loader=self.host.context_loader,
            live_guard=self.host.live_guard,
            adapter_factory=self.factory,
        )

    def factory(self, pin, *, workspace_root, before_engine_start):
        """Adapter factory handed to the runner; ``workspace_root`` is ignored by the fake."""
        return ScriptedAdapter(self, pin['model'], before_engine_start)

    def assert_engine_ran_once_and_closed(self):
        self.assertEqual(self.executed, 1)
        self.assertTrue(self.closed)

    def saved_results(self, trial_id):
        with closing(self.assets.store._conn()) as db:
            return db.execute(RESULT_SQL, (trial_id,)).fetchone()[0]

    async def test_cancel_during_checking_discards_result(self):
        runner = self.new_runner()
        trial_id = self.trial['trial_id']
        loop = asyncio.get_running_loop()
        checker_entered = asyncio.Event()
        release_checker = threading.Event()
        real_evaluate = improvement_evaluation.evaluate_trial

        def held_checker(*args, **kwargs):
            loop.call_soon_threadsafe(checker_entered.set)
            if not release_checker.wait(10):
                raise AssertionError('Synthetic checker ownership was not released')
            return real_evaluate(*args, **kwargs)

        cancel = {
            'kind': 'cancelled',
            'reason': 'owner_requested',
            'expected_generation': self.h.frozen['generation'],
            'event_key': 'stop-during-v2-checker',
        }
        with patch.object(improvement_evaluation, 'evaluate_trial', side_effect=held_checker):
            running = asyncio.create_task(runner.run(self.owner, trial_id))
            try:
                await asyncio.wait_for(checker_entered.wait(), 10)
                records = self.h.h.h.records()
                await asyncio.to_thread(records.begin_stop, self.owner, EXPERIMENT, **cancel)
            finally:
                release_checker.set()
            outcome = await asyncio.wait_for(running, 10)

        # The engine was already queried when the stop arrived, so the normal abort rule gives
        # "unknown" and nothing is stored.
        self.assertEqual(outcome['status'], 'unknown')
        self.assertIsNone(outcome['result'])
        self.assert_engine_ran_once_and_closed()
        self.assertEqual(self.saved_results(trial_id), 0)
        call = CallLedger(self.assets.store).get(outcome['attempts'][0]['call_id'])
        self.assertEqual(call['status'], 'interrupted')
        self.assertFalse(self.workspace_path.exists())

    async def test_replayed_v2_baseline_keeps_lineage_and_usage(self):
        runner = self.new_runner()
        trial_id = self.trial['trial_id']
        first = await runner.run(self.owner, trial_id)
        self.assertEqual(first['status'], 'completed', first)
        self.assert_engine_ran_once_and_closed()

        result = first['result']
        self.assertEqual(result['version'], 2)
        self.assertEqual(result['request_hash'], improvement_store._hash(self.h.request))
        self.assertEqual(result['experiment_lineage'], self.h.request['lineage'])
        self.assertNotIn('execution_records', [item['id'] for item in result['mandatory']])
        self.assertIn(result['verdict'], ('unknown', 'fail'))
        usage = result['usage']
        self.assertEqual((usage['tokens_in'], usage['tokens_out']), (3, 2))
        self.assertIsNone(usage['requests'])
        self.assertEqual(usage['coverage']['status'], 'partial')

        # Running again returns the stored result without touching the engine a second time.
        again = await runner.run(self.owner, trial_id)
        self.assertEqual(again['result'], result)
        self.assertEqual(self.executed, 1, 'the stored result is served, the engine is not rerun')

        self.h.h.plans().select(
            self.owner,
            EXPERIMENT,
            'keep_base',
            ordinal=None,
            expected_generation=self.h.frozen['generation'],
            event_key='stop-after-technical-v2-result',
        )
        self.assertEqual(self.trials.read_result(self.owner, trial_id, 1), result)
        review = PrivateReview(
            self.assets,
            pack_state_dir=self.skill_fixture.root / 'packs',
            fixture_observer=self.host.fixture_observer,
        )
        self.assertTrue(review.artifact(self.owner, trial_id, 1))


if __name__ == '__main__':
    unittest.main()
