"""One full coding turn on an API engine: Coding session, Full access, every hop real.

Run: python tests/run.py vong_lap_trinh_e2e

The model is a script standing in for httpx. It asks for a code search, then a ranged read,
then a single edit, then a test run through a terminal pipe, and finally answers. Each request
goes the way production does: `_cc_tool_loop` in the engine, `mcp_client.call_route`, and the
hub's builtin routes built for this Coding session. Tests of single parts cannot see a broken
hand-off between those layers; this one does.
"""

import _paths  # noqa: F401  - puts server/ on sys.path before the imports below
import asyncio
import json
import os

# The tool loop normally streams. A fake client.post that returns plain JSON is simpler, so
# the non-stream fallback is used here; streaming is covered in test_api_stream_vong.py.
os.environ['NAOTA_API_STREAM_TOOLS'] = '0'
import sys
import tempfile
from pathlib import Path

SANDBOX = tempfile.mkdtemp(prefix='naota-e2e-code-')
os.environ['NAOTA_STATE_DIR'] = SANDBOX

import coding_checkpoint  # noqa: E402
import coding_terminal  # noqa: E402
import engine  # noqa: E402
import mcp_hub  # noqa: E402
from coding_ctx import CodingToolContext  # noqa: E402

SESSION_ID = 'e2e'
failed_checks = []


def report(label, passed):
    print(f'{"ok  " if passed else "FAIL"} {label}')
    if not passed:
        failed_checks.append(label)


if os.name == 'nt' or not coding_terminal._git_bash():
    print('bỏ qua: cần bash (Windows CI)')
    print('OK - test_vong_lap_trinh_e2e: bỏ qua trên máy không có bash')
    sys.exit(0)

VAULT = Path(SANDBOX) / 'brain'
PROJECT = Path(SANDBOX) / 'du-an'
BUGGY_FILE = PROJECT / 'src' / 'tinh.py'
for folder in (VAULT, BUGGY_FILE.parent):
    folder.mkdir(parents=True)
# The bug the model has to fix: `cong` ("add") subtracts.
BUGGY_FILE.write_text('def cong(a, b):\n    return a - b\n', encoding='utf-8')

coding_context = CodingToolContext(
    session_id=SESSION_ID,
    workspace_root=str(PROJECT),
    workspace_roots=(str(PROJECT),),
    permission_mode='full',
)
tools, route = mcp_hub._builtin_tools(
    'full', str(VAULT), workspace_root=[str(PROJECT)], coding_ctx_cua_phien=coding_context
)
coding_checkpoint.luot_moi(SESSION_ID)

# The script: one tool call per model request, in this order, then the final answer.
SCRIPTED_CALLS = (
    ('naota_search_files', {'pattern': 'def cong'}),
    ('naota_read_file', {'path': 'src/tinh.py', 'offset': 1, 'limit': 50}),
    (
        'naota_edit_file',
        {'path': 'src/tinh.py', 'old_string': 'return a - b', 'new_string': 'return a + b'},
    ),
    (
        'naota_terminal',
        {'command': "cd src && python3 -c 'import tinh; print(tinh.cong(2, 3))' | tr -d '\\n'"},
    ),
)
CODING_KIT = {
    'naota_read_file',
    'naota_edit_file',
    'naota_search_files',
    'naota_terminal',
    'naota_process',
}
FINAL_REPLY = {'choices': [{'message': {'role': 'assistant', 'content': 'Đã sửa hàm cong.'}}]}
request_bodies = []


def tool_call_reply(index, name, arguments):
    """A chat-completions reply in which the assistant makes exactly one tool call."""
    function = {'name': name, 'arguments': json.dumps(arguments)}
    call = {'id': f'c{index}', 'type': 'function', 'function': function}
    return {'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [call]}}]}


class FixedReply:
    """The bits of an httpx.Response the engine touches, always a 200 with a set JSON body."""

    status_code = 200
    text = ''

    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body

    def raise_for_status(self):
        """Every scripted reply is a 200, so there is never anything to raise."""


class ScriptedClient:
    """Replaces httpx.AsyncClient: request N gets scripted call N, later ones the final reply."""

    def __init__(self, *args, **kwargs):
        """httpx constructor arguments are accepted and ignored."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        request_bodies.append(json)
        turn = len(request_bodies) - 1
        if turn >= len(SCRIPTED_CALLS):
            return FixedReply(FINAL_REPLY)
        return FixedReply(tool_call_reply(turn, *SCRIPTED_CALLS[turn]))


engine.httpx.AsyncClient = ScriptedClient


async def one_coding_turn():
    history = [{'role': 'user', 'content': 'sửa hàm cong'}]

    async def tool_loop():
        loop = engine._cc_tool_loop('http://x', {}, 'm', history, tools, route, {}, 'test')
        async for event in loop:
            yield event

    return [event async for event in engine.chay_trong_phien_coding(tool_loop)]


events = asyncio.run(one_coding_turn())
final_history = request_bodies[-1]['messages']
tool_outputs = [item['content'] for item in final_history if item.get('role') == 'tool']

called = [event['name'] for event in events if event.get('type') == 'tool_call']
report('the model called all 4 tools', called == [name for name, _args in SCRIPTED_CALLS])
report('the function is found in the repo', 'src/tinh.py:1:def cong' in tool_outputs[0])
report('the read comes with line numbers', tool_outputs[1].startswith('1|def cong'))
report(
    'exactly one spot edited, with a diff',
    tool_outputs[2].startswith('Đã sửa') and '+    return a + b' in tool_outputs[2],
)
report('the file on disk has changed', 'return a + b' in BUGGY_FILE.read_text())
report(
    'the terminal handled the pipe and cd, and printed the fixed result',
    tool_outputs[3].startswith('exit=0') and '5' in tool_outputs[3],
)
text_events = [event for event in events if event.get('type') == 'text']
report('the turn ends with an answer', any('Đã sửa' in e.get('content', '') for e in text_events))
checkpoints = coding_checkpoint.danh_sach(SESSION_ID)
report('exactly one restore point for this turn', len(checkpoints) == 1)
checkpoint_diff = coding_checkpoint.diff_file(SESSION_ID, checkpoints[0]['id'], 'src/tinh.py')
report(
    'the restore point holds the version from BEFORE the edit',
    '-    return a - b' in checkpoint_diff,
)
offered_tools = {tool['function']['name'] for tool in request_bodies[0]['tools']}
report('the tools offered to the model include the full coding kit', offered_tools >= CODING_KIT)

print()
if failed_checks:
    print(f'FAILED {len(failed_checks)}: {failed_checks}')
    sys.exit(1)
print('OK - test_vong_lap_trinh_e2e: tất cả pass')
