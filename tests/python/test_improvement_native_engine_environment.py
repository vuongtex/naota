"""When the engine owns its client, setting up the engine must not touch os.environ.

The owned transport seals an environment of its own, so the engine is not allowed to push
timeouts into os.environ ahead of it. The older default client keeps its startup timeout.
"""

from _paths import ROOT, SERVER  # noqa: F401

import asyncio
import os
import unittest
from unittest.mock import patch

import test_improvement_claude as claude_fixture

TIMEOUT_VARIABLES = ('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT', 'NAOTA_CLAUDE_INIT_TIMEOUT')
ALTERED_MESSAGE = 'engine altered environment before owned transport construction'


class _ClientConstructionReached(Exception):
    """Raised by the fake client builders so the query halts right at construction."""


def remove_timeout_variables():
    for name in TIMEOUT_VARIABLES:
        os.environ.pop(name, None)


def differing_keys(expected, actual):
    every_key = set(expected) | set(actual)
    return sorted(name for name in every_key if expected.get(name) != actual.get(name))


class EngineEnvironmentTests(unittest.TestCase):
    _profile_tests = claude_fixture.ProfileTests
    setUp = _profile_tests.setUp
    profile = _profile_tests.profile
    engine = _profile_tests.engine

    def run_until_client(self, engine, default_client):
        async def consume_query():
            with (
                patch.object(engine, 'is_available', return_value=True),
                patch('claude_agent_sdk.ClaudeSDKClient', side_effect=default_client),
            ):
                return [item async for item in engine.query('Pinned input')]

        with self.assertRaises(_ClientConstructionReached):
            asyncio.run(consume_query())

    def test_owned_factory_observes_exact_environment_before_any_db_conn(self):
        for init_timeout in (None, '900'):
            with self.subTest(init_timeout=init_timeout), patch.dict(os.environ):
                remove_timeout_variables()
                if init_timeout is not None:
                    os.environ['NAOTA_CLAUDE_INIT_TIMEOUT'] = init_timeout
                baseline = dict(os.environ)
                snapshots = []

                def owned_factory(options):
                    snapshots.append(dict(os.environ))
                    raise _ClientConstructionReached()

                owned_profile = self.profile()
                owned_profile.create_client = owned_factory
                bypass = AssertionError('factory bypass')
                self.run_until_client(self.engine(owned_profile), bypass)

                self.assertEqual(len(snapshots), 1)
                # The view inside the factory and the state after the run must both match.
                during, after = snapshots[0], dict(os.environ)
                self.assertEqual(differing_keys(baseline, during), [], ALTERED_MESSAGE)
                self.assertEqual(differing_keys(baseline, after), [], ALTERED_MESSAGE)

    def test_legacy_profile_retains_startup_timeout_before_default_constructor(self):
        with patch.dict(os.environ):
            remove_timeout_variables()
            observed_timeouts = []

            def fake_default_client(*, options):
                observed_timeouts.append(os.environ.get('CLAUDE_CODE_STREAM_CLOSE_TIMEOUT'))
                raise _ClientConstructionReached()

            self.run_until_client(self.engine(self.profile()), fake_default_client)
            self.assertEqual(observed_timeouts, ['300000'])


if __name__ == '__main__':
    unittest.main()
