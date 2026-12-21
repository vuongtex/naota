"""
A connection (MCP) error never carries a key out of the server.

MCP failures quote what the other side said: a 401 body that echoes the API key, a child process
printing `GITHUB_TOKEN=...` in its traceback, a URL with `?api_key=`. That text went as is to the
model (the tool result), the Connections page (failed start, handshake error) and the log. It is
now masked first and cut second: cutting first can split a key into a stub too short for any
pattern, and the stub then goes out unmasked.

Pinned here:
  1. `_shown_error` masks keys, then cuts; a key crossing the cut leaves no raw stub.
  2. An HTTP rejection (`_tom_tat_loi`, `_read_http_reply`) keeps its status and reason, not the key.
  3. The stdio stderr tail keeps its last line (the cause) and masks the key in it.
  4. A failed tool call returns masked text, and the failed-start note is masked too.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-mcpredact-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import httpx  # noqa: E402

import mcp_client  # noqa: E402

fails = []


def check(label, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + label + (f'  [{detail}]' if detail and not ok else ''))
    if not ok:
        fails.append(label)


OPENAI_KEY = 'sk-proj-' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
GITHUB_KEY = 'ghp_' + 'Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4'

# 1. mask, then cut
shown = mcp_client._shown_error(f'Invalid API key: {OPENAI_KEY}')
check('key masked', OPENAI_KEY not in shown and 'Invalid API key' in shown, shown)
# The key starts 8 characters before the cut: cut first, the stub `sk-proj-` + 2 chars matches
# nothing and its secret part would go out in the clear.
padded = 'x' * 290 + ' ' + OPENAI_KEY
naive = padded[:300]
check('the naive cut leaks a stub', naive.endswith(OPENAI_KEY[:9]), naive[-12:])
shown = mcp_client._shown_error(padded)
check('masked before the cut', OPENAI_KEY[:9] not in shown, shown[-20:])
check('cut to the limit', len(mcp_client._shown_error('y' * 900)) == 300)
tail = mcp_client._shown_error('a' * 500 + 'LAST', 100, keep_end=True)
check('keep_end keeps the tail', tail.startswith('...') and tail.endswith('LAST'), tail[-10:])
check(
    'empty stays empty', mcp_client._shown_error(None) == '' and mcp_client._shown_error('') == ''
)


# 2. HTTP rejection
def http_reply(status, body, kind='application/json'):
    request = httpx.Request('POST', 'https://mcp.example/mcp')
    return httpx.Response(status, text=body, headers={'content-type': kind}, request=request)


rejected = http_reply(
    401, '{"error": {"code": -32001, "message": "Invalid API key: ' + OPENAI_KEY + '"}}'
)
reason = mcp_client.McpHttpSession._tom_tat_loi(rejected)
check('rejection reason kept', 'Invalid API key' in reason, reason)
check('rejection key masked', OPENAI_KEY not in reason, reason)
raw = http_reply(403, f'Forbidden for token={GITHUB_KEY}', kind='text/plain')
reason = mcp_client.McpHttpSession._tom_tat_loi(raw)
check('plain-text body masked', GITHUB_KEY not in reason and 'Forbidden' in reason, reason)
parsed = mcp_client._read_http_reply(raw, 1)
message = parsed['error']['message']
check(
    'non-JSON reply masked', GITHUB_KEY not in message and parsed['error']['code'] == 403, message
)


# 3. stdio stderr tail
session = mcp_client.McpStdioSession('node', ['server.js'], label='t', key='t')
session._stderr.extend(
    [
        '    at boot (/srv/app/index.js:12:3)',
        f'Error: GITHUB_TOKEN={GITHUB_KEY} is not valid',
    ]
)
tail = session._err_tail()
check('stderr cause kept', tail.endswith('is not valid'), tail)
check('stderr key masked', GITHUB_KEY not in tail, tail)
session._stderr.clear()
session._stderr.extend(['z' * 1000, f'Error: GITHUB_TOKEN={GITHUB_KEY} is not valid'])
tail = session._err_tail(limit=60)
check('long stderr cut after masking', GITHUB_KEY not in tail and len(tail) <= 63, tail)


# 4. failed tool call
class _LeakySession:
    async def call_tool(self, name, arguments):
        raise RuntimeError(f'upstream refused Authorization: Bearer {OPENAI_KEY}')


pool = mcp_client.SessionPool()
spec = {'key': 'leaky', 'transport': 'http', 'url': 'https://mcp.example/mcp'}


async def run_failing_call():
    async def boom(current, action, idempotent=True, busy=False):
        return await action(_LeakySession())

    pool._retry = boom
    return await pool.call_tool(spec, 'list_orders', {})


answer = asyncio.run(run_failing_call())
check('tool error kept', answer.startswith('ERROR:') and 'upstream refused' in answer, answer)
check('tool error key masked', OPENAI_KEY not in answer, answer)

if fails:
    print(f'\n{len(fails)} FAILED')
    sys.exit(1)
print('\nAll passed')
