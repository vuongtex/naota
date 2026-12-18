"""Actual engine setup must not alter an owned client's sealed environment."""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import os
import unittest
from unittest.mock import patch

import test_improvement_claude as fixture


class EngineEnvironmentTests(unittest.TestCase):
    setUp = fixture.ProfileTests.setUp
    profile = fixture.ProfileTests.profile
    engine = fixture.ProfileTests.engine

    def test_owned_factory_observes_exact_environment_before_any_db_conn(self):
        class ConstructionReached(Exception):
            pass

        for configured in (None, '900'):
            with self.subTest(configured=configured), patch.dict(os.environ):
                os.environ.pop('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT', None)
                os.environ.pop('NAOTA_CLAUDE_INIT_TIMEOUT', None)
                if configured is not None:
                    os.environ['NAOTA_CLAUDE_INIT_TIMEOUT'] = configured
                wanted, seen_state = dict(os.environ), []
                profile = self.profile()

                def create_client(options):
                    seen_state.append(dict(os.environ))
                    raise ConstructionReached()

                profile.create_client = create_client
                engine = self.engine(profile)

                async def run():
                    with (
                        patch.object(engine, 'is_available', return_value=True),
                        patch(
                            'claude_agent_sdk.ClaudeSDKClient',
                            side_effect=AssertionError('factory bypass'),
                        ),
                    ):
                        return [signal async for signal in engine.query('Pinned input')]

                with self.assertRaises(ConstructionReached):
                    asyncio.run(run())
                self.assertEqual(len(seen_state), 1)
                for snapshot in (seen_state[0], dict(os.environ)):
                    modified = sorted(
                        key
                        for key in snapshot.keys() | wanted.keys()
                        if snapshot.get(key) != wanted.get(key)
                    )
                    self.assertEqual(
                        modified,
                        [],
                        'engine altered environment before owned transport construction',
                    )

    def test_legacy_profile_retains_startup_timeout_before_default_constructor(self):
        class ConstructionReached(Exception):
            pass

        with patch.dict(os.environ):
            os.environ.pop('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT', None)
            os.environ.pop('NAOTA_CLAUDE_INIT_TIMEOUT', None)
            seen_state = []

            def default_client(*, options):
                seen_state.append(os.environ.get('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT'))
                raise ConstructionReached()

            engine = self.engine(self.profile())

            async def run():
                with (
                    patch.object(engine, 'is_available', return_value=True),
                    patch('claude_agent_sdk.ClaudeSDKClient', side_effect=default_client),
                ):
                    return [signal async for signal in engine.query('Pinned input')]

            with self.assertRaises(ConstructionReached):
                asyncio.run(run())
            self.assertEqual(seen_state, ['300000'])


if __name__ == '__main__':
    unittest.main()
