"""Owner HTTP routes for the compose controls, served by a real ASGI app.

Listings (GET) and revokes have to be answered from cold metadata alone, without ever building
the live experiment service. `test_improvement_compose_outcomes` subclasses this suite and relies
on `calls`, `client`, `base`, `request`, `expect` and `live_service_allowed`.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import contextlib
import threading
import unittest
from unittest import mock

import fastapi
import httpx
from fastapi.responses import JSONResponse

import improvement_experiment_api as experiment_api
import improvement_store as IM
import test_improvement_compose_controls as controls

OVERSIZED_BODY = b' ' * (2 * 1024 * 1024 + 1)
COLD_LISTINGS = (('/compose-consents', 'consents'), ('/compositions', 'compositions'))
OWNER_COOKIE = {'cookie': 'owner=yes'}
SERVICE_INIT = 'improvement_experiment_service.ExperimentService.__init__'


class ComposeApiTests(controls.ComposeControlsTests):
    # Only the fixture is inherited: the parent's tests are switched off at the end of the file.

    async def asyncSetUp(self):
        await super().asyncSetUp()
        # Every dependency a route resolves leaves its name here, in order, so a test can tell
        # how far a request got.
        self.calls = []
        self.live_service_allowed = True
        self.foreign_brain = self.scaffold.f.f.f.host_files.other.brain_id
        self.app = fastapi.FastAPI()
        experiment_api.register(
            self.app,
            experiment_api.ExperimentApiDeps(
                read_store=self.traced('read', self.cold_store),
                resolve_brain=self.traced('brain', self.brain_for),
                owner_session=self.traced('owner', self.owner_gate),
                service=self.traced('service', self.live_service),
                write_store=self.traced('write', lambda: self.assets),
            ),
        )
        transport = httpx.ASGITransport(app=self.app)
        self.client = httpx.AsyncClient(transport=transport, base_url='http://test')
        self.addAsyncCleanup(self.client.aclose)
        self.base = f'/improvement-experiments/{self.experiment}'

    # What the routes are given

    def traced(self, label, provide):
        """Wrap ``provide`` so each use is written to ``calls`` before it runs."""

        def provider(*args):
            self.calls.append(label)
            return provide(*args)

        return provider

    def cold_store(self):
        return IM.read_existing(self.assets.store.path, self.assets.blobs)

    def live_service(self):
        if not self.live_service_allowed:
            raise AssertionError('a cold replay built the live service')
        return self.service

    def brain_for(self, brain):
        return self.owner.brain_id if brain == 'brain' else self.foreign_brain

    def owner_gate(self, request):
        if request.cookies.get('owner') != 'yes':
            return JSONResponse({'reason': 'owner_session_required'}, status_code=403)
        return None

    # Talking to the app

    async def request(self, method, route, **kwargs):
        """Send ``route`` under this experiment, with the owner cookie attached."""
        return await self.client.request(method, self.base + route, headers=OWNER_COOKIE, **kwargs)

    async def post_compose(self):
        grant = self.saved['authorization_id']
        return await self.request('POST', '/compose', json=self.payload(authorization_id=grant))

    def expect(self, reply, status=200):
        self.assertEqual(reply.status_code, status, reply.text)
        return reply

    def assert_not_resolved(self, *labels):
        """None of ``labels`` was asked for since ``calls`` was last cleared."""
        for label in labels:
            self.assertNotIn(label, self.calls)

    def go_cold(self):
        """From here on, building the live service fails the test."""
        self.live_service_allowed = False
        self.calls.clear()

    def no_cold_side_paths(self, message):
        """Refuse decryption, live-service construction and migration during a cold read."""
        return (
            self.refuse_decrypt(message),
            mock.patch(SERVICE_INIT, side_effect=AssertionError('GET cannot construct service')),
            mock.patch(
                'improvement_store.ensure', side_effect=AssertionError('GET cannot migrate')
            ),
        )

    async def test_routes_check_owner_shape_size_and_name_first(self):
        grant = self.saved['authorization_id']
        for operation in controls.ALL_CONTROLS:
            body = self.payload()
            if operation in controls.CONTROLS_NEEDING_GRANT:
                body['authorization_id'] = grant
            # No owner cookie and a foreign brain: turned away before anything else.
            self.expect(
                await self.client.post(f'{self.base}/{operation}?brain=other', json=body), 403
            )
            self.calls.clear()
            with_extra_field = dict(body, input_hash='a' * 64)
            self.expect(await self.request('POST', f'/{operation}', json=with_extra_field), 400)
            self.assert_not_resolved('service')
        oversized = await self.request('POST', '/compose-preview', content=OVERSIZED_BODY)
        self.assertEqual(oversized.status_code, 413)
        unknown = await self.request('POST', '/compose-arbitrary', json=self.payload())
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(self.operations(), [])

    async def test_consent_history_and_revoke_stay_cold_and_respect_schema(self):
        consent_body = self.payload(event_key='http-explicit-compose-consent')

        async def authorize():
            return self.expect(await self.request('POST', '/compose-authorize', json=consent_body))

        self.expect(await self.request('POST', '/compose-preview', json=self.payload()))
        grant = (await authorize()).json()['result']['authorization_id']
        record = self.service.records.get(self.owner, self.experiment)

        self.go_cold()
        self.assets.set_policy(
            self.owner, 'off', expected_version=0, event_key='http-off-before-cold-metadata'
        )
        self.calls.clear()
        with contextlib.ExitStack() as guards:
            for guard in self.no_cold_side_paths('GET cannot decrypt'):
                guards.enter_context(guard)
            for route, key in COLD_LISTINGS + (('/policy', 'policy'),):
                listing = self.expect(await self.request('GET', route))
                self.assertIn(key, listing.json())
                self.assertNotIn(self.owner.brain_id, listing.text)
            revoke_body = self.payload(
                authorization_id=grant, expected_generation=1, event_key='http-cold-revoke-compose'
            )
            revoke = self.expect(await self.request('POST', '/compose-revoke', json=revoke_body))
            self.assertEqual(revoke.json()['result']['status'], 'revoked')
            # Resending the first consent event returns the grant as it stands now: revoked.
            replayed = (await authorize()).json()['result']
            self.assertEqual((replayed['generation'], replayed['status']), (2, 'revoked'))
        self.assert_not_resolved('service')
        self.assertEqual(self.calls.count('write'), 1)
        self.assertEqual(self.service.records.get(self.owner, self.experiment), record)

        # On an older schema the history reads as empty and a revoke is turned away.
        with contextlib.closing(self.scaffold.store._conn()) as db:
            db.execute('UPDATE improvement_schema SET version=7 WHERE id=1')
            db.commit()
        for route, key in COLD_LISTINGS:
            self.assertEqual(self.expect(await self.request('GET', route)).json()[key], [])
        self.calls.clear()
        stale_revoke = self.payload(
            authorization_id=self.saved['authorization_id'],
            expected_generation=1,
            event_key='old-schema-cannot-revoke',
        )
        refused = await self.request('POST', '/compose-revoke', json=stale_revoke)
        self.assertEqual(refused.status_code, 403)
        self.assert_not_resolved('write')
        foreign = await self.request('GET', '/compose-consents?brain=other')
        self.assertEqual(foreign.status_code, 403)

    async def test_a_real_compose_is_listed_and_replayed_from_cold_metadata(self):
        self.synthetic_native()
        first = self.expect(await self.post_compose()).json()['result']
        self.assertEqual(first['status'], 'keep_base')

        self.go_cold()
        with self.refuse_decrypt('History cannot decrypt'):
            replay = self.expect(await self.post_compose()).json()['result']
            self.assertEqual(replay, first)
            listing = await self.request('GET', '/compositions')
        self.expect(listing)
        (entry,) = listing.json()['compositions']
        self.assertEqual(entry['composition_id'], first['composition_id'])
        self.assertEqual(entry['outcome'], 'keep_base')
        self.assertFalse(entry['business_proof'])
        self.assert_not_resolved('service')
        self.assertEqual(self.scaffold.queries, 1)

    async def test_a_duplicate_request_waits_for_the_live_run_it_matches(self):
        from improvement_compose_permissions import ComposePermissions

        self.synthetic_native()
        parked = asyncio.Event()
        unpark = asyncio.Event()
        replayed_start = threading.Event()
        genuine_replay = ComposePermissions.replay_control

        def watch_replay(metadata, *args, **kwargs):
            outcome = genuine_replay(metadata, *args, **kwargs)
            matched, record = outcome[0], outcome[1]
            if matched and record.get('status') == 'operation_recorded':
                replayed_start.set()
            return outcome

        async def hold_worker():
            parked.set()
            await unpark.wait()

        runner = self.service.operation_tasks.runner
        runner.adapter_factory = controls.adapter_factory_pausing_at_worker_ready(
            runner.adapter_factory, hold_worker
        )
        with mock.patch.object(ComposePermissions, 'replay_control', watch_replay):
            first = asyncio.create_task(self.post_compose())
            await asyncio.wait_for(parked.wait(), 20)
            second = asyncio.create_task(self.post_compose())
            try:
                self.assertTrue(await asyncio.to_thread(replayed_start.wait, 5))
                await asyncio.sleep(0.05)
                second_done_early = second.done()
            finally:
                unpark.set()
            first_reply, second_reply = await asyncio.gather(first, second)
        self.assertFalse(second_done_early, 'the duplicate did not join the run still in progress')
        self.expect(first_reply)
        self.assertEqual(second_reply.json(), first_reply.json())
        self.assertEqual(first_reply.json()['result']['status'], 'keep_base')
        self.assertEqual(self.scaffold.queries, 1)

    async def test_an_interrupted_start_replays_without_the_live_service(self):
        self.synthetic_native()
        begin = {
            'authorization_id': self.saved['authorization_id'],
            'expected_generation': self.generation,
        }
        begun = await asyncio.to_thread(
            self.service.composer._begin, self.owner, begin, 'owner-compose-facade'
        )
        self.go_cold()
        with self.refuse_decrypt('Cold interrupted replay cannot decrypt'):
            reply = await self.post_compose()
        outcome = self.expect(reply).json()['result']
        self.assertEqual(
            (outcome['status'], outcome['operation_status']), ('operation_recorded', 'pending')
        )
        self.assertEqual(outcome['operation_id'], begun['operation_id'])
        self.assert_not_resolved('service', 'write')
        self.assertEqual(self.scaffold.queries, 0)
        self.assertEqual(len(self.operations()), 1)


# The parent's own tests already run in their module; blank them here so each runs once.
for _inherited in tuple(vars(controls.ComposeControlsTests)):
    if _inherited.startswith('test_') and _inherited not in vars(ComposeApiTests):
        setattr(ComposeApiTests, _inherited, None)

if __name__ == '__main__':
    unittest.main()
