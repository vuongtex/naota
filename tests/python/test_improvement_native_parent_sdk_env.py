"""The parent's query environment as produced by the real SDK builder and owned transport.

Capture and IO are simulated, so no native child process is ever launched.
"""

from _paths import ROOT, SERVER  # noqa: F401

import copy
import os
import sys
import unittest

import test_improvement_native_sdk as sdk_fixture

_RUNS_HERE = os.name == 'nt' and sys.flags.isolated


async def _ignore_user_write(*_args, **_kwargs):
    pass


@unittest.skipUnless(_RUNS_HERE, 'actual owned SDK builder requires isolated Windows driver')
class ParentSDKEnvironmentTests(unittest.IsolatedAsyncioTestCase):
    # Take the SDK fixture's helpers one at a time so its tests are not collected again.
    _sdk_tests = sdk_fixture.NativeSDKTests
    asyncSetUp = _sdk_tests.asyncSetUp
    asyncTearDown = _sdk_tests.asyncTearDown
    preflight = _sdk_tests.preflight
    options = _sdk_tests.options
    policy = _sdk_tests.policy
    connect = _sdk_tests.connect

    def query_entry(self):
        queries = [item for item in self.owner._entries if item['purpose'] == 'query']
        return queries[0]

    async def test_actual_owned_sdk_query_dispatch_matches_purpose_specific_parent_environment(
        self,
    ):
        import improvement_native_parent as native_parent

        await self.preflight()
        owned = self.owner.transport(
            self.options(), query_policy=self.policy(), on_user_write=_ignore_user_write
        )
        await self.connect(owned)
        entry = self.query_entry()

        # The borrowed fixture keeps its source policy apart from its runtime pin, so that
        # single parent input is lined up here. Everything the SDK produced (argv,
        # environment and the captured dispatch) goes through as is.
        parent_pin = dict(self.owner._pin)
        parent_pin['profile_hash'] = self.owner._source_hash
        selected = {'sha256': parent_pin['cli_hash']}
        observation = {
            'purpose': 'query',
            'dispatch': copy.deepcopy(entry['dispatch']),
            'image': {'comparison': {'selected': selected}},
        }

        env = entry['environment']
        self.assertNotEqual(entry['dispatch']['environment_hash'], self.m._hash(self.env))
        self.assertEqual(env['CLAUDE_CODE_ENTRYPOINT'], 'sdk-py')
        self.assertEqual(env['PWD'], self.cwd)
        verdict = native_parent._dispatch(
            observation, parent_pin, self.env, self.cwd, self.policy()
        )
        self.assertIsNone(verdict)


if __name__ == '__main__':
    unittest.main()
