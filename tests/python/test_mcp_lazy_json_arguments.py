"""naota_run_tool must forward dynamic arguments intact and still go through the guarded call.

The lazy tool router takes arguments in three shapes: a dict, a JSON string in `args`, or a JSON
string in `args_json`. Whichever shape arrives, the granted tool has to receive the payload
unchanged. Broken or doubled input is turned away before anything is dispatched, and a tool that
was never granted cannot be reached at all.
"""

import _paths  # noqa: F401
import json
import os
import tempfile
import unittest

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='lazy-json-test-'))
from mcp_hub import _lazy_tools_and_route  # noqa: E402

FAKE_TOOL_NAME = 'synthetic_tool'


def fake_tool_spec():
    """A fresh catalogue entry for the one synthetic tool, so no test sees another's copy."""
    return {
        'name': FAKE_TOOL_NAME,
        'fn': FAKE_TOOL_NAME,
        'description': 'Synthetic only',
        'schema': {'type': 'object', 'properties': {'op': {'type': 'string'}}},
    }


class RunToolArgumentForwarding(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Every payload that reaches the guarded call of the granted tool, in order.
        self.received = []

        async def guarded_call(arguments):
            self.received.append(arguments)
            return json.dumps(arguments)

        grants = {FAKE_TOOL_NAME: {'call': guarded_call}}
        _tools, route = _lazy_tools_and_route([], {}, [fake_tool_spec()], grants, 8)
        self.run_tool = route['naota_run_tool']['call']

    async def call_fake_tool(self, **fields):
        return await self.run_tool({'name': FAKE_TOOL_NAME, **fields})

    async def test_json_string_with_nested_objects_is_forwarded_as_is(self):
        nested = {'op': 'ingest', 'event': {'sender_id': '123', 'ocr': {'bill_amount': 600000}}}
        await self.call_fake_tool(args_json=json.dumps(nested))
        self.assertEqual(self.received, [nested])

    async def test_dict_and_json_string_in_args_still_work(self):
        await self.call_fake_tool(args={'op': 'pending'})
        await self.call_fake_tool(args='{"op":"pending"}')
        self.assertEqual(self.received, [{'op': 'pending'}, {'op': 'pending'}])

    async def test_bad_or_double_arguments_are_refused_before_dispatch(self):
        refused = (
            {'args_json': '{'},
            {'args_json': '[]'},
            {'args_json': 1},
            {'args': {'op': 'get'}, 'args_json': '{"op":"pending"}'},
        )
        for request in refused:
            reply = await self.call_fake_tool(**request)
            self.assertTrue(reply.startswith('ERROR:'))
        self.assertEqual(self.received, [])

    async def test_tool_outside_the_grant_is_refused(self):
        reply = await self.run_tool({'name': 'not_granted', 'args_json': '{"op":"pending"}'})
        self.assertTrue(reply.startswith('ERROR:'))
        self.assertEqual(self.received, [])


if __name__ == '__main__':
    unittest.main()
