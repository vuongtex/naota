"""The owner's HTTP routes for opt-in quality contracts and read-only usage, on a running main.app with scripted
engines only."""

import _paths  # noqa: F401  (server/ on sys.path, test switches on)
import os, tempfile, unittest
from pathlib import Path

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
import _team_harness as TR  # noqa: E402

OBSERVE_POLICY = {'enabled': True, 'limit_migration': 'observe'}
OWNER_CONFIRM = [{'kind': 'owner_confirm', 'target': 'message'}]
TEAM_API = main._TEAM_API


def fake_engine_returning(reply, model='fake-model'):
    """An engine script whose run hands back `reply` straight away."""

    def engine_for(team, key, role):
        async def answer(request):
            return dict(reply)

        return 'fake', model, answer

    return engine_for


class QualityRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # No letter may leave for a real inbox or phone while these run.
        TEAM_API.deps.letter = TEAM_API.deps.phone = None
        cls.host = cls.enterClassContext(TR.LiveHost(main, fake_engine_returning({'text': 'Xong.'})))
        cls.client = cls.host.client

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

    def finished_job(self, reply, text, client_msg_id, criteria=None):
        """A job for `maker` whose engine answers `reply`, once all its team work is over."""
        self.host.engines.engine_for = fake_engine_returning(reply)
        # Paused, so that the job can be given its criteria before anyone starts on it.
        self.assertStatus(self.client.patch(self.url(), json={'status': 'paused'}), 200)
        posted = self.client.post(
            self.url('/messages'),
            json={
                'text': text,
                'as_job': True,
                'mentions': [self.maker_key()],
                'client_msg_id': client_msg_id,
            },
        )
        self.assertStatus(posted, 200)
        task_id = posted.json()['task_id']
        if criteria:
            saved = self.client.put(self.url(f'/tasks/{task_id}/acceptance'), json={'criteria': criteria})
            self.assertStatus(saved, 200)
        self.assertStatus(self.client.patch(self.url(), json={'status': 'active'}), 200)
        for _ in range(3):  # the acceptance check runs in a thread of its own after the job
            self.assertTrue(self.host.idle())
        return task_id

    def test_fallback_job_waits_for_owner_decision_tied_to_version(self):
        draft = {'text': 'A completed draft for owner review.', 'tokens_in': 2, 'tokens_out': 3}
        self.assertStatus(self.put_policy(dict(OBSERVE_POLICY, reference_usd=0)), 200)
        task_id = self.finished_job(draft, 'Prepare a draft.', 'quality-fallback')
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
        legacy = {'text': 'Legacy draft', 'tokens_in': 1, 'tokens_out': 1}
        task_id = self.finished_job(legacy, 'Prepare legacy draft', 'legacy-draft', OWNER_CONFIRM)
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
        self.assertEqual(self.task_status(task_id), 'done')


if __name__ == '__main__':
    unittest.main()
