"""Owner HTTP controls of improvement experiments, driven against the real services.

Every control must refuse a bearer token or a brain the caller does not own before it parses the
body or builds a service. Reading history (preparations, operations, semantic receipts) must stay
cold: no decryption, no source capture, no native probe.

test_improvement_view_api.py borrows `WorkflowApiTests.mount`, `owner_session`,
`service_factory`, `read_store`, `request` and `post`. Those names, the attributes they set and the
labels they record in `factory_calls` are therefore shared with that file.
"""

import _paths  # noqa: F401

import asyncio, json, threading, unittest
from contextlib import closing
from unittest.mock import patch

# Thư viện ngoài
from fastapi import FastAPI
from fastapi.responses import JSONResponse
import httpx

# Mã server được kiểm
import improvement_experiment_api as API
from improvement_experiment_service import ExperimentService
import improvement_store as IM
from improvement_trial_service import OwnerTrialService

# Dữ liệu mẫu mượn từ các file test khác
import test_improvement_preparation as fixtures
import test_improvement_preparation_execution as execution
import test_improvement_proposals as roles

EXPERIMENT = 'association-experiment'
EXPERIMENT_PATH = f'/improvement-experiments/{EXPERIMENT}'
OPERATIONS_PATH = f'{EXPERIMENT_PATH}/operations'
CONTROLS_UNDER_TEST = (
    'preparation-freeze',
    'preparation-next',
    'preparation-complete',
    'propose',
    'semantic-review',
    'semantic-arbitrate',
    'semantic-evidence',
)
# Extra body fields that would let a caller claim native steps already happened. The request
# models are closed, so each one must be refused.
FORGED_FIELDS = {
    'event_key': 'caller-minted-native-proof',
    'expected_generation': 1,
    'ready': True,
    'native_verdict': 'pass',
    'cell_position': 0,
    'capability_hash': 'a' * 64,
}
CAPABILITY_OK = {'supported': True, 'capability_hash': 'c' * 64}
TRIAL_VERIFY = 'improvement_preparation.ClaudeTrialAdapter.verify'
ROLE_VERIFY = 'improvement_operation_adapter.ClaudeOperationAdapter.verify'
ARBITRATION_EVENTS_SQL = (
    "SELECT count(*) FROM improvement_events WHERE operation='semantic_owner_arbitration'"
)
OWNER_HEADERS = {'cookie': 'owner=yes'}


def forbid(target, attribute, message):
    """Patch `target.attribute` so any call fails with `message`: the path must not reach it."""
    return patch.object(target, attribute, side_effect=AssertionError(message))


def note_call(case, label):
    case.factory_calls.append((label, threading.get_ident()))


def owner_required_answer(summary, rationale, candidate_id):
    """A reviewer answer that leaves the decision to the owner."""
    open_question = {
        'kind': 'uncertainty',
        'verdict': 'owner_required',
        'rationale': rationale,
        'source_refs': [{'kind': 'candidate', 'id': candidate_id}],
    }
    answer = {
        'version': 1,
        'verdict': 'owner_required',
        'summary': summary,
        'findings': [open_question],
    }
    return IM._json(answer)


def experiment_record(case):
    return case.f.plans.records.get(case.owner, EXPERIMENT)


def pass_only_acl(real):
    """Side effect that forwards Windows ACL commands to `real` and blocks everything else."""

    def forward(*args, **kwargs):
        return execution._acl_only(real, *args, **kwargs)

    return forward


def borrow(base, *names):
    """Class decorator that copies the attributes `names` from `base`."""

    def install(cls):
        for name in names:
            setattr(cls, name, getattr(base, name))
        return cls

    return install


class WorkflowApiTests(unittest.IsolatedAsyncioTestCase):
    factory = execution.PreparationExecutionTests.factory

    def setUp(self):
        preparation = fixtures.PreparationTests()
        preparation.setUp()
        self.addCleanup(preparation.doCleanups)
        self.f = preparation
        # The fixture blocks native, auth and model commands; the scratch workspace still needs
        # its Windows ACL commands, so only those get through.
        for target, real in (
            ('subprocess.run', execution._REAL_RUN),
            ('subprocess.Popen', execution._REAL_POPEN),
        ):
            self.enterContext(patch(target, side_effect=pass_only_acl(real)))
        self.owner, self.assets, self.host = preparation.owner, preparation.assets, preparation.host
        usage_dir = preparation.f.f.root / 'workflow-api-usage'
        usage_dir.mkdir()
        events_file = usage_dir / 'events.jsonl'
        replacements = (
            (execution.US, '_PATH', usage_dir / 'usage.json'),
            (execution.US, '_EVENTS_PATH', events_file),
            (execution.US, '_TELEMETRY_ERRORS', {}),
            (execution.UI, '_EVENTS_PATH', events_file),
            (execution.UI, 'DB_PATH', usage_dir / 'index.db'),
            (execution.UI, '_claude_dir', lambda: str(usage_dir / 'empty-native')),
            (execution.UI, '_codex_dir', lambda: str(usage_dir / 'empty-codex')),
        )
        for module, attribute, value in replacements:
            self.enterContext(patch.object(module, attribute, value))
        self.mount()

    # ---- shared with test_improvement_view_api.py (names, attributes and labels are fixed) ----

    def mount(self):
        self.owner_calls, self.factory_calls = [], []
        self.loop_thread = threading.get_ident()
        trial_service = OwnerTrialService(self.host)
        self.addAsyncCleanup(trial_service.close)
        experiments = ExperimentService(self.f.plans, trial_service)
        self.addAsyncCleanup(experiments.close)
        self.trial_service, self.service = trial_service, experiments
        self.trials = experiments.trials
        self.app = app = FastAPI()
        API.register(
            app,
            API.ExperimentApiDeps(
                read_store=self.read_store,
                resolve_brain=self.resolve_brain,
                owner_session=self.owner_session,
                service=self.service_factory,
            ),
        )
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url='http://test'
        )
        self.addAsyncCleanup(self.client.aclose)

    def owner_session(self, request):
        # Remember which thread asked, then let only the cookie owner=yes through.
        self.owner_calls.append(threading.get_ident())
        if request.cookies.get('owner') == 'yes':
            return None
        refusal = {'ok': False, 'reason': 'owner_session_required'}
        return JSONResponse(refusal, status_code=403)

    def service_factory(self):
        note_call(self, 'service')
        return self.service

    def read_store(self):
        note_call(self, 'read')
        return IM.read_existing(self.assets.store.path, self.assets.blobs)

    def resolve_brain(self, brain):
        note_call(self, 'brain')
        return self.owner.brain_id if brain == 'brain' else self.f.f.f.other.brain_id

    async def request(self, method, path, **kwargs):
        return await self.client.request(method, path, headers=OWNER_HEADERS, **kwargs)

    async def post(self, action, **data):
        return await self.request('POST', f'{EXPERIMENT_PATH}/{action}', json=data)

    def expect_ok(self, response):
        self.assertEqual(response.status_code, 200, response.text)

    # ---- private to this class ----

    def expect_status(self, response, code, note=None):
        self.assertEqual(response.status_code, code, note)

    def service_was_built(self):
        return any(label == 'service' for label, _thread in self.factory_calls)

    def assert_worker(self, *, starts):
        """The parked worker started `starts` engines and was closed afterwards."""
        self.assertEqual(self.starts, starts)
        self.assertTrue(self.closed)

    def park_trial_before_engine(self, runner):
        """Install the execution fixture's adapter; its worker pauses before the engine marker."""
        self.closed, self.starts = False, 0
        self.pause_before_start = True
        self.start_entered, self.start_release = asyncio.Event(), asyncio.Event()
        runner.adapter_factory = self.factory

    async def launch_parked_trial(self, event_key):
        with patch(TRIAL_VERIFY, return_value=CAPABILITY_OK):
            launched = await self.post(
                'preparation-next', expected_generation=2, event_key=event_key
            )
        self.expect_ok(launched)
        trial_id = launched.json()['result']['trial_id']
        self.admitted = type('Identity', (), {'trial_id': trial_id})()
        await asyncio.wait_for(self.start_entered.wait(), 10)
        return trial_id

    async def freeze(self, event_key):
        return await self.post('preparation-freeze', expected_generation=1, event_key=event_key)

    async def stop(self, generation, event_key):
        return await self.post('cancel', expected_generation=generation, event_key=event_key)

    # ---- tests ----

    async def test_token_is_refused_before_brain_body_or_service_for_each_control(self):
        bearer = {'authorization': 'Bearer synthetic-full-token'}
        for control in CONTROLS_UNDER_TEST:
            self.factory_calls.clear()
            refused = await self.client.post(
                f'/improvement-experiments/invalid/{control}?brain=foreign',
                content=b'invalid',
                headers=bearer,
            )
            self.expect_status(refused, 403, control)
            self.assertEqual(self.factory_calls, [])
        # Exactly one owner check per control, all of them on the event-loop thread.
        self.assertEqual(self.owner_calls, [self.loop_thread] * len(CONTROLS_UNDER_TEST))

    async def test_smuggled_native_fields_are_refused_before_any_service_exists(self):
        for control in CONTROLS_UNDER_TEST:
            self.factory_calls.clear()
            refused = await self.post(control, **FORGED_FIELDS)
            self.expect_status(refused, 400, (control, refused.text))
            self.assertFalse(self.service_was_built())

    async def test_freeze_is_a_true_compare_and_swap_hidden_from_other_brains(self):
        key = 'http-freeze-real-preparation'
        first = await self.freeze(key)
        self.expect_ok(first)
        outcome = first.json()['result']
        self.assertEqual(outcome['cell_count'], 1)
        self.assertEqual(outcome['generation'], 2)
        # The same key is a replay; a new key at the old generation loses the compare-and-swap.
        self.assertEqual((await self.freeze(key)).json(), first.json())
        self.expect_status(await self.freeze('http-stale-freeze-preparation'), 409)
        foreign = await self.request('GET', f'{EXPERIMENT_PATH}/preparation?brain=other')
        self.expect_status(foreign, 403)
        self.assertTrue(all(thread != self.loop_thread for _label, thread in self.factory_calls))

        self.expect_ok(await self.stop(2, 'http-stop-before-freeze-replay'))
        with forbid(self.assets.blobs, 'read', 'Stop replay cannot decrypt'):
            after_stop = await self.freeze(key)
        self.expect_ok(after_stop)
        self.assertEqual(after_stop.json(), first.json())

        # Following a restart the stored record still serves the replay, and no new native work
        # is accepted.
        restarted_trials = OwnerTrialService(self.host)
        self.addAsyncCleanup(restarted_trials.close)
        self.service = ExperimentService(self.f.plans, restarted_trials)
        self.addAsyncCleanup(self.service.close)
        with forbid(self.assets.blobs, 'read', 'Restart replay cannot decrypt'):
            after_restart = await self.freeze(key)
            fresh_work = await self.post(
                'propose', expected_generation=2, event_key='http-no-new-native-work-after-stop'
            )
        self.assertEqual(after_restart.json(), first.json())
        self.expect_status(fresh_work, 409)

    async def test_history_reads_build_no_execution_and_decrypt_nothing(self):
        self.f.freeze()
        self.factory_calls.clear()
        with (
            forbid(self.assets.blobs, 'read', 'Cold history cannot decrypt'),
            forbid(self.host, '_snapshot_observe', 'Cold history cannot capture'),
            forbid(self.service.execution, 'guard', 'Cold history cannot probe'),
        ):
            preparations = await self.request('GET', f'{EXPERIMENT_PATH}/preparation')
            operation_list = await self.request('GET', OPERATIONS_PATH)
            missing_operation = await self.request('GET', '/improvement-operations/missing')
            missing_history = await self.request(
                'GET', '/improvement-candidates/missing/semantic-history'
            )
        self.expect_ok(preparations)
        self.assertEqual(len(preparations.json()['preparations']), 1)
        self.assertEqual(operation_list.json()['operations'], [])
        self.expect_status(missing_operation, 403)
        self.expect_status(missing_history, 403)
        self.assertFalse(self.service_was_built())
        every_body = ''.join(
            reply.text
            for reply in (preparations, operation_list, missing_operation, missing_history)
        )
        self.assertNotIn(self.owner.brain_id, every_body)

    async def test_next_step_runs_on_the_real_trial_supervisor_and_stop_drains_it(self):
        self.f.freeze()
        self.park_trial_before_engine(self.trial_service.tasks.runner)
        key = 'http-real-preparation-next'
        trial_id = await self.launch_parked_trial(key)
        # The worker is held before its durable engine marker, so the stop must end that real,
        # owned lifetime and not a mocked start or readiness hook.
        cancelled = await self.stop(2, 'http-cancel-preparation-worker')
        self.expect_ok(cancelled)
        self.assertEqual(cancelled.json()['result']['current']['phase'], 'cancelled')
        self.assert_worker(starts=0)
        self.assertNotIn((self.owner.brain_id, trial_id), self.service.tasks._tasks)
        with (
            forbid(self.assets.blobs, 'read', 'Admission replay cannot decrypt'),
            forbid(self.service.tasks, 'start', 'Replay cannot redispatch'),
        ):
            again = await self.post('preparation-next', expected_generation=2, event_key=key)
        self.expect_ok(again)
        replayed = again.json()['result']
        self.assertEqual(replayed['trial_id'], trial_id)
        self.assertEqual(replayed['status'], 'cancelled')

    async def test_complete_waits_for_and_seals_the_real_baseline_result(self):
        self.expect_ok(await self.freeze('http-freeze-before-complete'))
        self.park_trial_before_engine(self.service.tasks.runner)
        trial_id = await self.launch_parked_trial('http-start-before-complete')
        running_job = self.service.tasks._tasks[(self.owner.brain_id, trial_id)][1]

        async def complete(event_key):
            return await self.post(
                'preparation-complete', expected_generation=2, event_key=event_key
            )

        self.expect_status(await complete('http-complete-before-terminal-result'), 409)
        self.start_release.set()
        await self.service.tasks._join(running_job)
        self.assertEqual(self.trials.get(self.owner, trial_id)['status'], 'completed')
        sealed_reply = await complete('http-complete-after-terminal-result')
        self.expect_ok(sealed_reply)
        sealed = sealed_reply.json()['result']
        self.assertEqual(sealed['phase'], 'proposing')
        self.assertEqual(sealed['result_refs'][0]['trial_id'], trial_id)
        self.assert_worker(starts=1)


@borrow(roles.ProposalTests, 'prepare', 'factory', 'adapter', 'body_patch')
@borrow(
    WorkflowApiTests,
    'mount',
    'owner_session',
    'service_factory',
    'read_store',
    'resolve_brain',
    'request',
    'post',
    'stop',
    'expect_ok',
    'expect_status',
)
class RoleWorkflowApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        roles.ProposalTests.setUp(self)
        self.mount()

    def queue_role_reply(self, reply):
        """Reset the proposal fixture's adapter so its next answer is `reply`."""
        self.acked, self.closed = asyncio.Event(), asyncio.Event()
        self.hang = False
        self.body = reply
        self.service.operation_tasks.runner.adapter_factory = self.adapter

    def stage(self, event_key):
        authoring = self.f.plans.authoring
        return authoring.stage(self.owner, EXPERIMENT, self.body_patch(), event_key=event_key)

    def role_capability_ok(self):
        return patch(ROLE_VERIFY, return_value=CAPABILITY_OK)

    def cold_history(self, decrypt_message, capture_message):
        return (
            forbid(self.assets.blobs, 'read', decrypt_message),
            forbid(self.host, '_snapshot_observe', capture_message),
        )

    def assert_native_queries(self, expected):
        self.assertEqual(self.native_queries, expected)

    async def test_malformed_review_is_reported_and_replays_cold_after_stop(self):
        await self.prepare()
        candidate = self.stage('http-manual-invalid-semantic-candidate')
        self.queue_role_reply(
            '```json\n{"version":1,"verdict":"pass","summary":"Synthetic assessment."}\n```'
        )
        body = {
            'candidate_id': candidate['candidate_id'],
            'expected_generation': 3,
            'event_key': 'http-invalid-semantic-output',
        }
        with self.role_capability_ok():
            first = await self.post('semantic-review', **body)
        self.expect_ok(first)
        outcome = first.json()['result']
        self.assertEqual(outcome['status'], 'invalid_output')
        self.assertNotIn('receipt_id', outcome)
        self.assert_native_queries(1)

        generation = experiment_record(self)['generation']
        self.host.revoke(
            self.owner, EXPERIMENT, expected_generation=1, event_key='http-invalid-output-revoke'
        )
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='http-invalid-output-off'
        )
        self.expect_ok(await self.stop(generation, 'http-invalid-output-stop'))
        guard_decrypt, guard_capture = self.cold_history(
            'Stopped invalid-output history stays cold', 'No source capture on replay'
        )
        with guard_decrypt, guard_capture:
            again = await self.post('semantic-review', **body)
        self.expect_ok(again)
        self.assertEqual(again.json()['result'], outcome)
        self.assert_native_queries(1)

    async def test_propose_review_owner_decision_then_revoked_history_over_http(self):
        await self.prepare()
        self.queue_role_reply(
            IM._json({'version': 1, 'kind': 'patches', 'patches': [self.body_patch()]})
        )

        async def propose():
            return await self.post(
                'propose', expected_generation=3, event_key='http-propose-real-native-product'
            )

        async def review(candidate_id, generation):
            return await self.post(
                'semantic-review',
                candidate_id=candidate_id,
                expected_generation=generation,
                event_key='http-semantic-real-native-product',
            )

        with self.role_capability_ok():
            proposal_reply = await propose()
            self.expect_ok(proposal_reply)
            proposal = proposal_reply.json()['result']
            candidate_id = proposal['candidates'][0]['candidate_id']
            self.body = owner_required_answer(
                'Owner meaning needs confirmation.',
                'Confirm the exact intended meaning.',
                candidate_id,
            )
            review_reply = await review(candidate_id, proposal['generation'])
        self.expect_ok(review_reply)
        receipt = review_reply.json()['result']
        self.assertEqual(receipt['verdict'], 'owner_required')

        generation = experiment_record(self)['generation']
        wrong_experiment = await self.request(
            'POST',
            '/improvement-experiments/another-experiment/semantic-evidence',
            json={
                'candidate_id': candidate_id,
                'expected_generation': generation,
                'event_key': 'http-wrong-candidate-experiment',
            },
        )
        self.expect_status(wrong_experiment, 403)

        owner_decision = {
            'candidate_id': candidate_id,
            'receipt_id': receipt['receipt_id'],
            'verdict': 'pass',
            'reason': 'Owner confirms this exact intended meaning.',
            'expected_binding_hash': receipt['binding_hash'],
        }

        async def arbitrate(expected_generation, event_key):
            return await self.post(
                'semantic-arbitrate',
                **owner_decision,
                expected_generation=expected_generation,
                event_key=event_key,
            )

        async def evidence(event_key):
            return await self.post(
                'semantic-evidence',
                candidate_id=candidate_id,
                expected_generation=generation,
                event_key=event_key,
            )

        self.expect_status(await arbitrate(generation - 1, 'http-stale-owner-semantic-cas'), 409)
        decision_reply = await arbitrate(generation, 'http-owner-semantic-cas')
        self.expect_ok(decision_reply)
        evidence_reply = await evidence('http-current-semantic-evidence')
        self.expect_ok(evidence_reply)
        report = evidence_reply.json()['result']
        # The owner's pass is recorded as an assessment, never as proof for the business.
        self.assertEqual(report['owner_assessment']['verdict'], 'pass')
        self.assertEqual(report['verdict'], 'unknown')
        self.assertFalse(report['business_proof'])
        self.assertNotIn('engine_config', evidence_reply.text)
        self.assertNotIn('before', report)
        self.assert_native_queries(2)

        self.host.revoke(
            self.owner,
            EXPERIMENT,
            expected_generation=1,
            event_key='http-revoke-after-role-evidence',
        )
        with forbid(self.assets.blobs, 'read', 'Revoked history must not decrypt'):
            receipts_reply = await self.request(
                'GET', f'/improvement-candidates/{candidate_id}/semantic-history'
            )
            operation_list = await self.request('GET', OPERATIONS_PATH)
        self.expect_ok(receipts_reply)
        self.assertEqual(receipts_reply.json()['receipts'][0]['receipt_id'], receipt['receipt_id'])
        self.assertEqual(len(operation_list.json()['operations']), 2)
        self.expect_status(await evidence('http-revoked-semantic-evidence'), 403)

        self.expect_ok(await self.stop(generation, 'http-stop-before-historical-role-retries'))
        # After the stop every earlier request is served from history, without new native work.
        guard_decrypt, guard_capture = self.cold_history(
            'Historical role replay cannot decrypt', 'Historical replay cannot capture'
        )
        with guard_decrypt, guard_capture:
            replays = (
                (await propose(), proposal_reply),
                (await review(candidate_id, proposal['generation']), review_reply),
                (await arbitrate(generation, 'http-owner-semantic-cas'), decision_reply),
            )
        for replay, original in replays:
            self.assertEqual(replay.json(), original.json())
        self.assert_native_queries(2)

    async def test_stop_and_double_cancel_wait_for_the_owner_reason_writer(self):
        await self.prepare()
        candidate_id = self.stage('http-stage-candidate-for-owner-arbitration-stop')['candidate_id']
        self.queue_role_reply(
            owner_required_answer(
                'Confirm exact owner meaning.',
                'Owner interpretation needed.',
                candidate_id,
            )
        )
        with self.role_capability_ok():
            review_reply = await self.post(
                'semantic-review',
                candidate_id=candidate_id,
                expected_generation=3,
                event_key='http-semantic-before-arbitration-stop',
            )
        self.expect_ok(review_reply)
        receipt = review_reply.json()['result']
        generation = experiment_record(self)['generation']

        # Block the thread writing the owner's reason so that the stop arrives halfway through.
        reason = 'Owner exact meaning while stopping.'
        writer_blocked = threading.Event()
        writer_release = threading.Event()
        real_write = self.assets.blobs.write

        def blocking_write(brain, raw):
            if json.loads(raw) == {'reason': reason}:
                writer_blocked.set()
                if not writer_release.wait(10):
                    raise AssertionError('Reason thread was not released')
            return real_write(brain, raw)

        async def wait_for_stopping_phase():
            for _poll in range(200):
                if experiment_record(self)['phase'] == 'stopping':
                    return
                await asyncio.sleep(0.005)

        with patch.object(self.assets.blobs, 'write', side_effect=blocking_write):
            arbitration = asyncio.create_task(
                self.post(
                    'semantic-arbitrate',
                    candidate_id=candidate_id,
                    receipt_id=receipt['receipt_id'],
                    expected_generation=generation,
                    expected_binding_hash=receipt['binding_hash'],
                    verdict='pass',
                    reason=reason,
                    event_key='http-owner-reason-before-stop',
                )
            )
            stop_task = None
            try:
                self.assertTrue(await asyncio.to_thread(writer_blocked.wait, 10))
                stop_task = asyncio.create_task(
                    self.stop(generation, 'http-stop-owner-reason-thread')
                )
                await wait_for_stopping_phase()
                self.assertEqual(experiment_record(self)['phase'], 'stopping')
                # Cancelling the request twice still must not abandon the blocked writer thread.
                arbitration.cancel()
                arbitration.cancel()
                await asyncio.sleep(0.02)
                self.assertFalse(arbitration.done())
                self.assertFalse(stop_task.done())
                writer_release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await arbitration
                stop_reply = await stop_task
                self.expect_ok(stop_reply)
                self.assertEqual(stop_reply.json()['result']['current']['phase'], 'cancelled')
                with closing(self.assets.store._conn()) as reader:
                    (arbitration_events,) = reader.execute(ARBITRATION_EVENTS_SQL).fetchone()
                    self.assertEqual(arbitration_events, 0)
            finally:
                writer_release.set()
                tasks = [arbitration] if stop_task is None else [arbitration, stop_task]
                await asyncio.gather(*tasks, return_exceptions=True)


if __name__ == '__main__':
    unittest.main()
