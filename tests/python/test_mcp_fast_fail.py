"""An MCP source that just failed to start answers at once instead
of being respawned on every call.

    python tests/run.py mcp_fast_fail      (no network)

Previously every `tools/call` to a dead source started a fresh
session: a hung stdio server waits up to 90 seconds in
`initialize`, and the model usually retries the same tool two or
three times, so one loop iteration could sit for minutes and pay
tokens for turns that could never work. `connect_health` already
knew the source was down, but only reported it; nothing on the
call path read it.

The pool now remembers a STARTUP failure (the request was never
sent) for `_DOWN_TTL` seconds and answers those calls
immediately. It does not remember a failure in the middle of a
call: the server may only be slow, and that case already has its
own rule (no resend of a tool that may have taken effect)."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-mcp-fast-fail-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import mcp_client  # noqa: E402

_fails = []


def expect(name, predicate, additional=''):
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (('  [' + repr(additional) + ']') if not predicate else '')
    )
    if not predicate:
        _fails.append(name)


class ScriptedSession:
    """Session double: `starts` counts how many times the pool had to build and
    start one."""

    start_count = 0
    startup_failure = None  # raised by ensure_init (startup failure)
    midcall_failure = None  # raised by call_tool after a good start (mid-call failure)

    def __init__(self):
        self._ready = False

    async def ensure_init(self):
        if self._ready:
            return
        ScriptedSession.start_count += 1
        if ScriptedSession.startup_failure:
            raise ScriptedSession.startup_failure
        self._ready = True

    async def call_tool(self, name, arguments):
        await self.ensure_init()
        if ScriptedSession.midcall_failure:
            raise ScriptedSession.midcall_failure
        return {'content': [{'type': 'text', 'text': 'ok'}]}

    async def list_tools(self):
        await self.ensure_init()
        return [{'name': 't'}]

    async def close(self):
        pass


def fresh_pool():
    p = mcp_client.SessionPool()
    p._make = lambda spec: ScriptedSession()
    (
        ScriptedSession.start_count,
        ScriptedSession.startup_failure,
        ScriptedSession.midcall_failure,
    ) = 0, None, None
    return p


SPEC = {'key': 'pos-1', 'transport': 'stdio', 'command': 'npx', 'args': ['pos-mcp'], 'label': 'POS'}


def call(pool, spec=SPEC):
    return asyncio.run(pool.call_tool(spec, 'list_orders', {}))


# == A startup failure is remembered ==
pool = fresh_pool()
ScriptedSession.startup_failure = RuntimeError('process closed stdout (ModuleNotFoundError: mcp)')
initial = call(pool)
starts_after_first = ScriptedSession.start_count
second = call(pool)
expect('the first call reports the startup error', str(initial).startswith('ERROR'), initial)
expect(
    'the second call within the window does not start the source again',
    ScriptedSession.start_count == starts_after_first,
    (starts_after_first, ScriptedSession.start_count),
)
expect(
    'the fast answer is an error that names the real cause',
    str(second).startswith('ERROR') and 'ModuleNotFoundError' in str(second),
    second,
)

# == The window ends ==
mcp_client._DOWN_TTL, saved_ttl = 0, mcp_client._DOWN_TTL
call(pool)
expect(
    'after the window the source is tried again', ScriptedSession.start_count > starts_after_first
)
mcp_client._DOWN_TTL = saved_ttl

# == Recovery clears the mark ==
pool = fresh_pool()
ScriptedSession.startup_failure = RuntimeError('process closed stdout')
call(pool)
ScriptedSession.startup_failure = None
tools = asyncio.run(pool.list_tools(SPEC))  # what the Check button and the health sweep do
before = ScriptedSession.start_count
ok = call(pool)
expect(
    'a good tools/list (Check button, health sweep) clears the mark', tools and 'ok' in str(ok), ok
)

# == New credentials or config are tried at once ==
pool = fresh_pool()
ScriptedSession.startup_failure = RuntimeError('401 unauthorized')
call(pool)
ScriptedSession.startup_failure = None
before = ScriptedSession.start_count
ok = call(pool, dict(SPEC, env={'POS_TOKEN': 'new'}))
expect(
    'a changed spec (new token, new env) is not blocked by the old mark',
    ScriptedSession.start_count == before + 1 and 'ok' in str(ok),
    ok,
)

# == A failure in the middle of a call is not remembered ==
pool = fresh_pool()
ScriptedSession.midcall_failure = TimeoutError('tool did not answer after 120s')
call(pool)
ScriptedSession.midcall_failure = None
ok = call(pool)
expect('a mid-call timeout does not block the next call', 'ok' in str(ok), ok)

expect(
    'no em dash in the new source (CLAUDE.md rule)',
    chr(0x2014) not in open(__file__, encoding='utf-8').read(),
)

print()
if _fails:
    print(f'{len(_fails)} FAIL')
    sys.exit(1)
print('ALL PASS')
