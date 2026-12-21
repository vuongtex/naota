"""A source that just failed to start gets an instant error, not a fresh spawn per call.

Run with `python tests/run.py mcp_fast_fail`; no network.

Previously every `tools/call` to a dead MCP source built a new session. A stdio server stuck
in `initialize` can take up to 90 seconds to give up, and models like to retry the same tool
two or three times, so one loop iteration could hang for minutes while paying for turns that
could never succeed. `connect_health` knew the source was down, but only showed it; the call
path never asked.

Now the pool remembers a failure DURING STARTUP (the request was never sent) for `_DOWN_TTL`
seconds and answers calls to that source at once. A failure IN THE MIDDLE of a call is not
remembered: the server may only be slow, and that case has its own rule already (a tool that
may have run is never sent twice).
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import asyncio
import os
import sys
import tempfile
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-mcp-fast-fail-'))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

import mcp_client  # noqa: E402

failures = []

POS = {'key': 'pos-1', 'label': 'POS', 'transport': 'stdio', 'command': 'npx', 'args': ['pos-mcp']}


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{detail!r}]'))
    if not passed:
        failures.append(label)


class ScriptedSession:
    """Stand-in MCP session. The class attributes are the script every session follows."""

    starts = 0  # sessions the pool has built and started so far
    fail_on_start = None  # raised while starting, so the start never completes
    fail_in_call = None  # raised by call_tool after a successful start
    started = False

    def _start_once(self):
        ScriptedSession.starts += 1
        if ScriptedSession.fail_on_start:
            raise ScriptedSession.fail_on_start
        self.started = True

    async def ensure_init(self):
        if not self.started:
            self._start_once()

    async def call_tool(self, name, arguments):
        await self.ensure_init()
        if ScriptedSession.fail_in_call:
            raise ScriptedSession.fail_in_call
        return {'content': [{'type': 'text', 'text': 'ok'}]}

    async def list_tools(self):
        await self.ensure_init()
        return [{'name': 't'}]

    async def close(self):
        """Nothing to release."""


def new_pool(fail_on_start=None, fail_in_call=None):
    """A SessionPool that builds ScriptedSessions, with the script reset to the given failures."""
    ScriptedSession.starts = 0
    ScriptedSession.fail_on_start = fail_on_start
    ScriptedSession.fail_in_call = fail_in_call
    pool = mcp_client.SessionPool()
    pool._make = lambda spec: ScriptedSession()
    return pool


def call_orders(pool, spec=POS):
    return asyncio.run(pool.call_tool(spec, 'list_orders', {}))


def startup_failure_is_remembered():
    """A failed start is kept for the next call, until the window runs out."""
    pool = new_pool(fail_on_start=RuntimeError('process closed stdout (ModuleNotFoundError: mcp)'))
    first = call_orders(pool)
    starts_after_first = ScriptedSession.starts
    second = call_orders(pool)
    expect('the first call reports the startup error', str(first).startswith('ERROR'), first)
    expect(
        'the second call within the window does not start the source again',
        ScriptedSession.starts == starts_after_first,
        (starts_after_first, ScriptedSession.starts),
    )
    expect(
        'the fast answer is an error that names the real cause',
        str(second).startswith('ERROR') and 'ModuleNotFoundError' in str(second),
        second,
    )
    # Closing the window lets the source be tried once more.
    with patch.object(mcp_client, '_DOWN_TTL', 0):
        call_orders(pool)
        expect(
            'after the window the source is tried again',
            ScriptedSession.starts > starts_after_first,
        )


def good_listing_clears_the_mark():
    """A successful tools/list (run by Check and by the health sweep) removes the mark."""
    pool = new_pool(fail_on_start=RuntimeError('process closed stdout'))
    call_orders(pool)
    ScriptedSession.fail_on_start = None
    listed = asyncio.run(pool.list_tools(POS))
    reply = call_orders(pool)
    expect(
        'a good tools/list (Check button, health sweep) clears the mark',
        listed and 'ok' in str(reply),
        reply,
    )


def changed_spec_is_tried_at_once():
    """New credentials or settings mean a different source, so the old mark does not apply."""
    pool = new_pool(fail_on_start=RuntimeError('401 unauthorized'))
    call_orders(pool)
    ScriptedSession.fail_on_start = None
    starts_before = ScriptedSession.starts
    reply = call_orders(pool, dict(POS, env={'POS_TOKEN': 'new'}))
    expect(
        'a changed spec (new token, new env) is not blocked by the old mark',
        ScriptedSession.starts == starts_before + 1 and 'ok' in str(reply),
        reply,
    )


def mid_call_failure_leaves_no_mark():
    """Only start-up failures count; a timeout inside a started call is not remembered."""
    pool = new_pool(fail_in_call=TimeoutError('tool did not answer after 120s'))
    call_orders(pool)
    ScriptedSession.fail_in_call = None
    reply = call_orders(pool)
    expect('a mid-call timeout does not block the next call', 'ok' in str(reply), reply)


startup_failure_is_remembered()
good_listing_clears_the_mark()
changed_spec_is_tried_at_once()
mid_call_failure_leaves_no_mark()

with open(__file__, encoding='utf-8') as source_file:
    this_source = source_file.read()
expect('no em dash in the new source (CLAUDE.md rule)', chr(0x2014) not in this_source)

print()
if failures:
    print(f'{len(failures)} FAIL')
    sys.exit(1)
print('ALL PASS')
