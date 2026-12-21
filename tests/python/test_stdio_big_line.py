"""tools/list from a stdio MCP server may arrive as one NDJSON line far past 64 KB.

Run with: python tests/run.py stdio_big_line

No pytest and no network: the server on the other end is a `python -c` script built below.

Background: asyncio.create_subprocess_exec caps every StreamReader line at 64 KB unless told
otherwise. The Google Workspace connector (workspace-mcp) sends tools/list as a single JSON line
of several hundred KB (dozens of tools, each with a long docstring), and readline() died with
"Separator is found, but chunk is longer than limit". That LimitOverrunError surfaces as a
ValueError, so the Connect button only showed "Không kết nối được (ValueError)" and nothing more.
This file makes sure the line limit stays wide enough.
"""

import _paths  # noqa: F401  (puts server/ on sys.path, see _paths.py)
import asyncio
import json
import sys

import mcp_client  # noqa: E402

failures = []


def check(name, passed):
    print(f'{"ok  " if passed else "FAIL"} {name}')
    if not passed:
        failures.append(name)


DESCRIPTION_SIZE = 200_000
SCHEMA = {'type': 'object'}

# The fake server answers initialize as usual and tools/list with a single line of about 200 KB.
# Requests without an id are notifications and, as JSON-RPC requires, get no answer.
FAKE_SERVER = f"""
import json, sys

SIZE = {DESCRIPTION_SIZE}
REPLIES = {{
    "initialize": {{"capabilities": {{}}, "protocolVersion": "2025-06-18",
                    "serverInfo": {{"name": "fake", "version": "1"}}}},
    "tools/list": {{"tools": [{{"name": "big_tool", "description": "x" * SIZE,
                                "inputSchema": {{"type": "object"}}}}]}},
}}

for raw in sys.stdin:
    raw = raw.strip()
    request = json.loads(raw) if raw else {{}}
    if request.get("id") is not None:
        answer = REPLIES.get(request.get("method"), {{}})
        reply = {{"jsonrpc": "2.0", "id": request["id"], "result": answer}}
        print(json.dumps(reply), flush=True)
"""

# How mcp_client describes a server it starts as a local command.
spec = {
    'key': 'test-big-line',
    'transport': 'stdio',
    'command': sys.executable,
    'args': ['-c', FAKE_SERVER],
    'env': {},
    'label': 'fake-big',
}


async def list_tools_once():
    try:
        return await mcp_client.pool.list_tools(spec)
    finally:
        await mcp_client.pool.close_all()


# Guard against a toothless test: the reply line must truly be longer than asyncio's 64 KB.
fake_tool = {'name': 'big_tool', 'description': 'x' * DESCRIPTION_SIZE, 'inputSchema': SCHEMA}
reply_bytes = len(json.dumps({'jsonrpc': '2.0', 'id': 2, 'result': {'tools': [fake_tool]}})) + 1
check(
    f'CANARY: dòng tools/list giả ({reply_bytes} byte) vượt trần 64KB mặc định',
    reply_bytes > 64 * 1024,
)

# Whatever goes wrong while listing or looking at the result becomes one FAIL line naming it.
try:
    tools = asyncio.run(list_tools_once())
    check('đọc được tools/list một dòng lớn (không nổ LimitOverrun/ValueError)', True)
    single = tools[0] if len(tools) == 1 else {}
    check('bóc đúng 1 tool', single.get('name') == 'big_tool')
    description = tools[0].get('description') or ''
    check('mô tả tool về đủ, không mất đuôi', len(description) == DESCRIPTION_SIZE)
except Exception as error:
    reason = f'{type(error).__name__}: {str(error)[:80]}'
    check(f'đọc được tools/list một dòng lớn (không nổ {reason})', False)

if failures:
    print(f'\nFAIL - test_stdio_big_line: {len(failures)} lỗi: {failures}')
    sys.exit(1)
print('\nOK - test_stdio_big_line: tất cả pass')
