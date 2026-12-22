"""The owner's skill candidate routes over HTTP, exercised with a real ASGI client.

Three promises are held: the owner check comes before everything else, a cold read decrypts no
blob and never starts the operations pool, and a request cancelled midway still lets its encrypted
write run to the end.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)

import asyncio
import threading
import unittest
from importlib.util import find_spec
from unittest import mock

import fastapi
import fastapi.responses
import httpx

import improvement_store
import test_improvement_skill_candidates as scaffolds

# Imported only when present, so a tree without the module fails with a readable message.
candidate_api = None
if find_spec('improvement_candidate_api'):
    import improvement_candidate_api as candidate_api

EXPERIMENT = 'experiment-owner'
CANDIDATES = '/improvement-candidates'
OWNER_LIST = f'{CANDIDATES}?experiment_id={EXPERIMENT}'
BASELINE_REVIEW = f'/improvement-candidate-baselines/{EXPERIMENT}/review'
NESTED_TOO_DEEP = b'{"value":' + b'[' * 40 + b'0' + b']' * 40 + b'}'
ONE_BYTE_OVER_LIMIT = b' ' * (2 * 1024 * 1024 + 1)

# Request bodies that are turned away before the write store or the operations pool is touched.
REFUSED_BODIES = (
    (b'{"experiment_id":"x","experiment_id":"y"}', 400),
    (NESTED_TOO_DEEP, 400),
    (b'{"actor":"pretend-owner"}', 400),
    (ONE_BYTE_OVER_LIMIT, 413),
)
PATHS_WITH_BAD_QUERY = (
    '/improvement-candidate-contexts?slug=../x',
    '/improvement-candidates?experiment_id=../x',
)


class CandidateApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.assertIsNotNone(candidate_api, 'improvement_candidate_api is missing from the server')
        base = scaffolds.SkillCandidateTests()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.scaffold = base
        self.assets = base.f.assets
        self.loop_thread = threading.get_ident()
        # Every dependency a route asked for, as (name, thread id), in the order asked.
        self.calls = []
        self.pool = candidate_api.CandidateOperations()
        self.addAsyncCleanup(self.pool.close)
        routes_app = fastapi.FastAPI()
        candidate_api.register(
            routes_app,
            candidate_api.CandidateApiDeps(
                read_store=self.read_store,
                write_store=self.write_store,
                resolve_brain=self.brain_for,
                owner_session=self.owner_gate,
                operations=self.operations_pool,
                pack_state_dir=lambda: base.f.root / 'packs',
            ),
        )
        transport = httpx.ASGITransport(app=routes_app)
        self.client = httpx.AsyncClient(transport=transport, base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)

    def note(self, dependency):
        self.calls.append((dependency, threading.get_ident()))

    def dependencies_used(self):
        return [name for name, _thread in self.calls]

    def owner_gate(self, request):
        self.note('owner')
        if request.cookies.get('owner') != 'yes':
            return fastapi.responses.JSONResponse(
                {'ok': False, 'reason': 'owner_session_required'}, status_code=403
            )
        return None

    def brain_for(self, value):
        self.note('brain')
        brains = {'brain': self.scaffold.owner.brain_id, 'other': self.scaffold.f.other.brain_id}
        if value not in brains:
            raise ValueError('unknown_brain')
        return brains[value]

    def read_store(self):
        self.note('read')
        return improvement_store.read_existing(self.assets.store.path, self.assets.blobs)

    def write_store(self):
        self.note('write')
        return self.assets

    def operations_pool(self):
        self.note('operations')
        return self.pool

    async def as_owner(self, method, path, **kwargs):
        """Send as the owner (cookie set), merged with any headers the caller passes."""
        headers = {'cookie': 'owner=yes', **kwargs.pop('headers', {})}
        return await self.client.request(method, path, headers=headers, **kwargs)

    def stage_body(self, key='candidate-api-stage'):
        return {'experiment_id': EXPERIMENT, 'patch': self.scaffold.patch(), 'event_key': key}

    async def stage_candidate(self):
        staged = await self.as_owner('POST', CANDIDATES, json=self.stage_body())
        self.assertEqual(staged.status_code, 201, staged.text)
        return staged.json()['candidate']

    async def test_owner_check_runs_first_even_for_a_full_api_token(self):
        only_owner_check = [('owner', self.loop_thread)]
        # A bearer token does not make an owner session, and the junk body is never parsed.
        token_header = {'authorization': 'Bearer full-api-token'}
        refused = await self.client.post(CANDIDATES, content=b'not json', headers=token_header)
        self.assertEqual(refused.status_code, 403)
        self.assertEqual(self.calls, only_owner_check)
        for path in PATHS_WITH_BAD_QUERY:
            self.calls.clear()
            anonymous = await self.client.get(path)
            self.assertEqual(anonymous.status_code, 403)
            self.assertEqual(self.calls, only_owner_check)

    async def test_malformed_bodies_are_refused_before_any_write_path(self):
        for body, expected_status in REFUSED_BODIES:
            self.calls.clear()
            response = await self.as_owner('POST', CANDIDATES, content=body)
            self.assertEqual(response.status_code, expected_status, response.text)
            used = self.dependencies_used()
            self.assertNotIn('write', used)
            self.assertNotIn('operations', used)

    async def test_cold_reads_skip_decryption_and_the_operations_pool(self):
        no_decrypt = AssertionError('a cold metadata read decrypted a blob')
        with mock.patch.object(self.assets.blobs, 'read', side_effect=no_decrypt):
            contexts = await self.as_owner('GET', '/improvement-candidate-contexts?slug=report')
            self.assertEqual(contexts.status_code, 200, contexts.text)
            self.assertEqual(len(contexts.json()['contexts']['items']), 1)
            listed = await self.as_owner('GET', OWNER_LIST)
            self.assertEqual(listed.json()['candidates'], [])
        used = self.dependencies_used()
        self.assertNotIn('operations', used)
        self.assertNotIn('write', used)
        # The owner check alone may run on the event loop; stores are reached from a worker thread.
        store_threads = [thread for name, thread in self.calls if name != 'owner']
        self.assertTrue(all(thread != self.loop_thread for thread in store_threads))

    async def test_baseline_review_returns_the_exact_text_and_refuses_edits(self):
        base = self.scaffold
        body = {'target_id': base.patch()['target_id']}
        response = await self.as_owner('POST', BASELINE_REVIEW, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        baseline = response.json()['review']
        self.assertEqual(baseline['baseline']['text'].encode('utf-8'), base.raw)
        self.assertEqual(baseline['baseline']['hash'], base.patch()['before_hash'])
        self.assertLessEqual(baseline['editable_start'], base.start)
        foreign = await self.as_owner('POST', f'{BASELINE_REVIEW}?brain=other', json=body)
        self.assertEqual(foreign.status_code, 403)
        base.f.skill.write_bytes(base.raw + b'changed')
        drifted = await self.as_owner('POST', BASELINE_REVIEW, json=body)
        self.assertEqual(drifted.status_code, 409)
        base.f.skill.write_bytes(base.raw)

    async def test_stage_review_authorize_then_revoke(self):
        candidate = await self.stage_candidate()
        candidate_url = f'{CANDIDATES}/{candidate["candidate_id"]}'
        reviewed = await self.as_owner('POST', f'{candidate_url}/review', json={})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        after_hash = reviewed.json()['review']['after']['hash']
        self.assertEqual(after_hash, candidate['content_hash'])

        approval = {
            'expected_generation': 1,
            'before_hash': candidate['base_hash'],
            'after_hash': candidate['content_hash'],
            'event_key': 'candidate-api-approve',
        }
        granted = await self.as_owner('POST', f'{candidate_url}/authorize', json=approval)
        self.assertEqual(granted.status_code, 200, granted.text)
        authority = granted.json()['authority']
        revoke_url = f'/improvement-edit-authorities/{authority["authority_id"]}/revoke'
        revocation = {'expected_generation': 1, 'event_key': 'candidate-api-revoke'}
        withdrawn = await self.as_owner('POST', revoke_url, json=revocation)
        self.assertEqual(withdrawn.status_code, 200, withdrawn.text)
        self.assertEqual(withdrawn.json()['authority']['status'], 'revoked')

        # Posting the same approval again returns the first record instead of granting anew.
        repeat = await self.as_owner('POST', f'{candidate_url}/authorize', json=approval)
        self.assertEqual(repeat.json()['authority'], authority)
        listing = await self.as_owner('GET', OWNER_LIST)
        first = listing.json()['candidates'][0]
        self.assertEqual(first['edit_authority']['status'], 'revoked')
        self.assertEqual(first['semantic_status'], 'unreviewed')

    async def test_other_brain_and_policy_off_cannot_start_new_work(self):
        candidate = await self.stage_candidate()
        foreign_url = f'{CANDIDATES}/{candidate["candidate_id"]}/review?brain=other'
        foreign = await self.as_owner('POST', foreign_url, json={})
        self.assertEqual(foreign.status_code, 403, foreign.text)
        self.assets.set_policy(
            self.scaffold.owner, 'off', expected_version=0, event_key='api-policy-off'
        )
        # With the policy off a recorded event still replays, but new work is refused.
        replay = await self.as_owner('POST', CANDIDATES, json=self.stage_body())
        self.assertEqual(replay.status_code, 201, replay.text)
        self.assertEqual(replay.json()['candidate'], candidate)
        new_work = await self.as_owner(
            'POST', CANDIDATES, json=self.stage_body('new-stage-while-off')
        )
        self.assertEqual(new_work.status_code, 403, new_work.text)

    async def test_cancel_twice_and_shutdown_still_finish_the_real_write(self):
        first_write_held = threading.Event()
        release = threading.Event()
        real_write = self.assets.blobs.write
        completed = []

        def hold_the_first_write(*args):
            if not first_write_held.is_set():
                first_write_held.set()
                if not release.wait(10):
                    raise RuntimeError('the test never released the held write')
            written = real_write(*args)
            completed.append(written)
            return written

        with mock.patch.object(self.assets.blobs, 'write', side_effect=hold_the_first_write):
            pending = asyncio.create_task(self.as_owner('POST', CANDIDATES, json=self.stage_body()))
            self.assertTrue(await asyncio.to_thread(first_write_held.wait, 5))
            # A second cancel arrives while the first is still being handled.
            pending.cancel()
            await asyncio.sleep(0.02)
            pending.cancel()
            shutdown = asyncio.create_task(self.pool.close())
            await asyncio.sleep(0.03)
            self.assertFalse(pending.done(), 'cancelling the request dropped the SQL/blob write')
            self.assertFalse(shutdown.done(), 'shutdown did not wait for the held write')
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await pending
            await shutdown
        staged = self.scaffold.records.list(self.scaffold.owner, EXPERIMENT)
        self.assertEqual(len(staged), 1)
        self.assertGreaterEqual(len(completed), 3)
        self.assertFalse(self.pool._operations)
        with self.assertRaises(RuntimeError):
            await self.pool.run(lambda: self.fail('a closed pool ran a job'))


if __name__ == '__main__':
    unittest.main()
