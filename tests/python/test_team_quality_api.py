"""The owner's HTTP routes for opt-in quality contracts and read-only usage, on fake engines only."""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import asyncio, os, tempfile, unittest
from pathlib import Path
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-quality-api-')
BRAIN = Path(tempfile.mkdtemp(prefix='naota-quality-brain-'))
OTHER = Path(tempfile.mkdtemp(prefix='naota-quality-other-'))
AGENTS = BRAIN / 'agents'
AGENTS.mkdir()
for slug in ('leader', 'maker'):
    (AGENTS / f'{slug}.md').write_text(
        f'---\nname: {slug}\nrole: Helper\n---\nStay in scope.\n', encoding='utf-8'
    )

import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

OBSERVE_POLICY = {'enabled': True, 'limit_migration': 'observe'}
OWNER_CONFIRM = [{'kind': 'owner_confirm', 'target': 'message'}]
TEAM_API = main._TEAM_API


def fake_engine_returning(reply, model='fake-model'):
    """Stand-in for engine_for whose run() hands back `reply` straight away."""

    def engine_for(team, key, role):
        async def answer(request):
            return dict(reply)

        return 'fake', model, answer

    return engine_for


def close_without_running(coro):
    return coro.close() if hasattr(coro, 'close') else None


def drop_notification(*args):
    return None


class QualityRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The team API must never start real background work or send notices while these run.
        TEAM_API.deps.spawn, TEAM_API.deps.notify = close_without_running, drop_notification
        cls.client = TestClient(main.app, base_url='http://127.0.0.1:8080')

    def setUp(self):
        self.own_brain = f'?brain={BRAIN}'
        response = self.client.post(
            f'/teams{self.own_brain}',
            json={'name': self.id(), 'members': ['leader', 'maker'], 'leader_slug': 'leader'},
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.team = response.json()['team']
        self.team_path = f'/teams/{self.team["team_id"]}'

    # Helpers, so that every test reads as a plain list of requests.
    def url(self, suffix='', brain_query=None):
        return self.team_path + suffix + (brain_query or self.own_brain)

    def put_policy(self, body, brain_query=None):
        return self.client.put(self.url('/quality-policy', brain_query), json=body)

    def maker_key(self):
        makers = [member for member in self.team['members'] if member['slug'] == 'maker']
        return makers[0]['agent_key']

    def assertStatus(self, response, code):
        self.assertEqual(response.status_code, code, response.text)

    def read_acceptance(self, task_id):
        path = f'/tasks/{task_id}/acceptance'
        return path, self.client.get(self.url(path)).json()['acceptance']

    def task_status(self, task_id):
        return TEAM_API.deps.task_store().get_task(task_id)['status']

    def test_policy_starts_off_and_only_observes_cost(self):
        current = self.client.get(self.url('/quality-policy'))
        self.assertStatus(current, 200)
        self.assertFalse(current.json()['policy']['enabled'])
        saved = self.put_policy(dict(OBSERVE_POLICY, reference_usd=0.01))
        self.assertStatus(saved, 200)
        self.assertEqual(saved.json()['policy']['cost_behavior'], 'observe_only')
        shown = self.client.get(self.url()).json()['team']
        self.assertTrue(shown['quality_policy']['enabled'])

    def test_bad_policy_values_are_rejected(self):
        for reference in (-1, 'NaN', 'Infinity', True):
            response = self.put_policy(dict(OBSERVE_POLICY, reference_usd=reference))
            self.assertStatus(response, 400)
        self.assertStatus(self.put_policy({'cost_behavior': 'stop'}), 400)

    def test_template_has_versions(self):
        template_url = self.url('/acceptance-template')
        self.assertIsNone(self.client.get(template_url).json()['template'])
        body = {'expected_version': 0, 'criteria': OWNER_CONFIRM}
        saved = self.client.put(template_url, json=body)
        self.assertStatus(saved, 200)
        self.assertEqual(saved.json()['template']['version'], 1)
        # Version 0 is out of date now, so the same save is turned away.
        self.assertStatus(self.client.put(template_url, json=body), 409)

    def test_other_brain_cannot_see_or_change_the_team(self):
        foreign = f'?brain={OTHER}'
        for name in ('quality-policy', 'acceptance-template', 'usage'):
            self.assertStatus(self.client.get(self.url(f'/{name}', foreign)), 404)
        self.assertStatus(self.put_policy(dict(OBSERVE_POLICY), foreign), 404)

    def test_usage_is_read_only_and_scoped_to_team_tasks(self):
        usage = self.client.get(self.url('/usage'))
        self.assertStatus(usage, 200)
        self.assertEqual(usage.json()['usage']['cost_behavior'], 'observe_only')
        self.assertStatus(self.client.get(self.url('/tasks/not-this-team/usage')), 404)

    def test_fallback_job_waits_for_owner_decision_tied_to_version(self):
        queued = []
        draft = {'text': 'A completed draft for owner review.', 'tokens_in': 2, 'tokens_out': 3}
        self.enterContext(
            mock.patch.object(TEAM_API.deps, 'engine_for', fake_engine_returning(draft))
        )
        self.enterContext(mock.patch.object(TEAM_API.deps, 'spawn', queued.append))

        def close_leftovers():
            for job in queued:
                if hasattr(job, 'close'):
                    job.close()

        self.addCleanup(close_leftovers)

        self.assertStatus(self.put_policy(dict(OBSERVE_POLICY, reference_usd=0)), 200)
        posted = self.client.post(
            self.url('/messages'),
            json={
                'text': 'Prepare a draft.',
                'as_job': True,
                'mentions': [self.maker_key()],
                'client_msg_id': 'quality-fallback',
            },
        )
        self.assertStatus(posted, 200)
        task_id = posted.json()['task_id']

        async def drain():
            job_runner = TEAM_API.runner()
            await job_runner.dispatch_once(wait=True)
            while queued:
                job = queued.pop(0)
                if asyncio.iscoroutine(job):
                    await job
            await job_runner.wait_jobs()

        asyncio.run(drain())
        acceptance_path, acceptance = self.read_acceptance(task_id)
        self.assertEqual(acceptance['status'], 'review', acceptance)
        self.assertNotEqual(self.task_status(task_id), 'done')

        decide_url = self.url(acceptance_path + '/decide')
        unbound = {
            'decision': 'accept',
            'revision': acceptance['revision'],
            'round': acceptance['rounds'],
        }
        # Missing the contract version and output hash, the decision is refused.
        self.assertStatus(self.client.post(decide_url, json=unbound), 409)
        bound = {
            **unbound,
            'contract_version': acceptance['contract_version'],
            'output_manifest_hash': acceptance['output_manifest_hash'],
            'decision_key': 'owner-click-one',
        }
        self.assertStatus(self.client.post(decide_url, json=bound), 200)
        # Sending the very same click a second time changes nothing.
        self.assertStatus(self.client.post(decide_url, json=bound), 200)
        self.assertEqual(self.task_status(task_id), 'done')

    def test_old_style_decision_without_snapshot_still_works(self):
        job_runner = TEAM_API.runner()
        legacy = fake_engine_returning(
            {'text': 'Legacy draft', 'tokens_in': 1, 'tokens_out': 1}, model='fake'
        )
        self.enterContext(mock.patch.object(job_runner, 'engine_for', legacy))
        team_id = self.team['team_id']
        task_id = job_runner.submit(
            team_id,
            'Prepare legacy draft',
            as_job=True,
            mentions=[self.maker_key()],
            client_msg_id='legacy-draft',
        )['task_id']
        job_runner.set_acceptance(team_id, task_id, OWNER_CONFIRM)

        async def finish_job():
            await job_runner.dispatch_once(wait=True)
            await job_runner.wait_jobs()

        asyncio.run(finish_job())
        acceptance_path, acceptance = self.read_acceptance(task_id)
        self.assertEqual(acceptance['status'], 'review', acceptance)
        decided = self.client.post(
            self.url(acceptance_path + '/decide'),
            json={
                'decision': 'accept',
                'revision': acceptance['revision'],
                'round': acceptance['rounds'],
            },
        )
        self.assertStatus(decided, 200)


if __name__ == '__main__':
    unittest.main()
