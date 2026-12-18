"""Codex chat turns take the owner's messages mid-way (codex_steer.py, `codex
app-server` + `turn/steer`).

Two layers:
1. Always: a fake `codex` (a Python script speaking the app-server JSON-RPC and the `exec --json` stream) drives
   CodexCLI.query. Covers the steer handed over while a command runs, the profile passed as `-c` instead of `-p`,
   model/sandbox/approval in thread/start, a refused steer put back for the next turn, the fallback to `codex exec`
   when the turn cannot start on app-server, and when the path is used at all.
2. When the real Codex CLI is installed: the same steer against a fake OpenAI Responses endpoint, end to end.

Run:
    python tests/run.py codex_steer"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

scratch = Path(tempfile.mkdtemp(prefix='naota-codex-steer-'))
os.environ['NAOTA_STATE_DIR'] = str(scratch / 'state')
os.environ['CODEX_HOME'] = str(scratch / 'codex-home')
(scratch / 'codex-home').mkdir()

import steer_inbox as si  # noqa: E402
import codex_steer  # noqa: E402
from claude_cli import CodexCLI  # noqa: E402

breaks = []


def verify(label2, predicate) -> None:
    print(('ok   ' if predicate else 'FAIL ') + label2)
    if not predicate:
        breaks.append(label2)


# == pure helpers ==
ov_val = []
codex_steer._flatten(
    '',
    {
        'mcp_servers': {
            'naota': {
                'url': 'http://h/mcp',
                'startup_timeout_sec': 20,
                'http_headers': {'Authorization': 'Bearer x"y', 'X-Naota-Mode': 'full'},
            }
        }
    },
    ov_val,
)
verify(
    'profile flattens into -c overrides, header names unquoted',
    'mcp_servers.naota.url="http://h/mcp"' in ov_val
    and 'mcp_servers.naota.startup_timeout_sec=20' in ov_val
    and 'mcp_servers.naota.http_headers.Authorization="Bearer x\\"y"' in ov_val
    and 'mcp_servers.naota.http_headers.X-Naota-Mode="full"' in ov_val,
)
try:
    codex_steer._flatten('', {'a.b': 1}, [])
    verify('a dotted key cannot be passed with -c', False)
except ValueError:
    verify('a dotted key cannot be passed with -c', True)
ei = codex_steer.exec_item(
    {
        'type': 'commandExecution',
        'id': 'c1',
        'command': 'ls',
        'aggregatedOutput': 'x',
        'exitCode': 0,
        'status': 'completed',
    }
)
verify(
    "commandExecution reads as exec's command_execution",
    ei
    == {
        'id': 'c1',
        'type': 'command_execution',
        'command': 'ls',
        'aggregated_output': 'x',
        'exit_code': 0,
        'status': 'completed',
    },
)
ei = codex_steer.exec_item(
    {
        'type': 'mcpToolCall',
        'id': 'm1',
        'server': 'naota',
        'tool': 'pos_stats',
        'arguments': {'a': 1},
        'status': 'inProgress',
    }
)
verify(
    'mcpToolCall reads as mcp_tool_call',
    ei['type'] == 'mcp_tool_call' and ei['tool'] == 'pos_stats' and ei['status'] == 'in_progress',
)
ei = codex_steer.exec_item(
    {'type': 'fileChange', 'id': 'f1', 'changes': [{'path': '/b/x.md', 'kind': {'type': 'add'}}]}
)
verify(
    'fileChange keeps its paths',
    ei['type'] == 'file_change' and ei['changes'][0] == {'path': '/b/x.md', 'kind': 'add'},
)

# == when the path is used ==
cli0_val = CodexCLI.__new__(CodexCLI)
cli0_val.steer = True
verify('not outside a chat turn', not codex_steer.wanted(cli0_val))
cred = si.INBOX.open('w0')
verify('inside a chat turn with an open inbox', codex_steer.wanted(cli0_val))
cli0_val.steer = False
verify('not for an engine that is not the chat engine', not codex_steer.wanted(cli0_val))
cli0_val.steer = True
os.environ[codex_steer.ENV_SWITCH] = '0'
verify('NAOTA_CODEX_STEER=0 turns it off', not codex_steer.wanted(cli0_val))
del os.environ[codex_steer.ENV_SWITCH]
si.INBOX.close('w0', token=cred)

# == a fake codex ==
stub = r"""#!/usr/bin/env python3
import json, os, sys, threading, time
argv = sys.argv[1:]
open(os.environ["FAKE_ARGV"], "a").write(json.dumps(argv) + "\n")
if "exec" in argv:
    for ev in ({"type": "thread.started", "thread_id": "ex1"}, {"type": "turn.started"},
               {"type": "item.completed", "item": {"id": "i1", "type": "agent_message", "text": "EXEC PATH"}},
               {"type": "turn.completed", "usage": {"input_tokens": 3, "output_tokens": 2}}):
        print(json.dumps(ev), flush=True)
    sys.exit(0)
lock = threading.Lock()
steers = []
def out(m):
    with lock:
        sys.stdout.write(json.dumps(m) + "\n"); sys.stdout.flush()
def note(method, **p):
    out({"method": method, "params": p})
def turn(tid, ref, tu):
    note("turn/started", threadId=tid, turn={"id": tu, "status": "inProgress"})
    if os.environ.get("FAKE_LEADIN"):
        lead = {"type": "agentMessage", "id": "lead" + tu, "text": "Em tra danh sách lớp hiện có để xác nhận ạ."}
        if os.environ.get("FAKE_LEADIN") == "phase":
            lead["phase"] = "commentary"
        note("item/completed", threadId=tid, turnId=tu, item=lead)
    if not os.environ.get("FAKE_NO_CMD"):
        cmd = {"type": "commandExecution", "id": "c1", "command": "sleep 1", "aggregatedOutput": "", "status": "inProgress"}
        note("item/started", threadId=tid, turnId=tu, item=cmd)
        time.sleep(float(os.environ.get("FAKE_TOOL_S", "1")))
        note("item/completed", threadId=tid, turnId=tu, item={**cmd, "aggregatedOutput": "A\n", "exitCode": 0, "status": "completed"})
    note("item/completed", threadId="sub-thread", turnId="x", item={"type": "agentMessage", "id": "s", "text": "SUB AGENT"})
    note("thread/tokenUsage/updated", threadId=tid, turnId=tu, tokenUsage={"last": {"inputTokens": 10, "outputTokens": 4}})
    time.sleep(0.4)
    with lock:
        said = " ".join(steers)
    text = "DONE" + (" BANANA" if "BANANA" in said else "")
    if os.environ.get("FAKE_DELTA"):
        for part in (text[:2], text[2:]):
            note("item/agentMessage/delta", threadId=tid, turnId=tu, itemId="a" + tu, delta=part)
            time.sleep(0.05)
    note("item/completed", threadId=tid, turnId=tu, item={"type": "agentMessage", "id": "a" + tu, "text": text})
    note("thread/tokenUsage/updated", threadId=tid, turnId=tu, tokenUsage={"last": {"inputTokens": 5, "outputTokens": 1}})
    with lock:
        ended[0] = True
    note("turn/completed", threadId=tid, turn={"id": tu, "status": "completed"})
ended = [False]
nturn = [0]
for line in sys.stdin:
    m = json.loads(line)
    meth, mid, p = m.get("method"), m.get("id"), m.get("params") or {}
    if meth in ("initialize",):
        out({"id": mid, "result": {"userAgent": "fake"}})
    elif meth == "thread/start":
        open(os.environ["FAKE_ARGV"], "a").write(json.dumps({"thread/start": p}) + "\n")
        out({"id": mid, "result": {"thread": {"id": "th1"}}})
    elif meth == "thread/resume":
        if p.get("threadId") == "dead":
            out({"id": mid, "error": {"code": -32600, "message": "no rollout found for thread id dead"}})
        else:
            out({"id": mid, "result": {"thread": {"id": p["threadId"]}}})
    elif meth == "turn/start":
        nturn[0] += 1
        tu = "tu%d" % nturn[0]
        with lock:
            ended[0] = False
        open(os.environ["FAKE_ARGV"], "a").write(json.dumps({"turn/start": p}) + "\n")
        out({"id": mid, "result": {"turn": {"id": tu, "status": "inProgress"}}})
        threading.Thread(target=turn, args=(p["threadId"], p, tu), daemon=True).start()
    elif meth == "turn/steer":
        with lock:
            late = ended[0] or os.environ.get("FAKE_REFUSE_STEER")
            if not late:
                steers.append(json.dumps(p.get("input")))
        if late:
            out({"id": mid, "error": {"code": -32600, "message": "no active turn"}})
        else:
            out({"id": mid, "result": {"turnId": p.get("expectedTurnId")}})
"""
stub2 = scratch / 'codex'
stub2.write_text(stub.replace('#!/usr/bin/env python3', '#!' + sys.executable), encoding='utf-8')
stub2.chmod(stub2.stat().st_mode | stat.S_IEXEC)
if os.name == 'nt':
    (scratch / 'codex.cmd').write_text(f'@"{sys.executable}" "{stub2}" %*\r\n', encoding='utf-8')
    stub2 = scratch / 'codex.cmd'
os.environ['FAKE_ARGV'] = str(scratch / 'argv.jsonl')
(scratch / 'codex-home' / 'naota.config.toml').write_text(
    '[mcp_servers.naota]\nurl = "http://127.0.0.1:7777/hub/mcp"\nstartup_timeout_sec = 20\n'
    '[mcp_servers.naota.http_headers]\n"Authorization" = "Bearer tok"\n"X-Naota-Mode" = "full"\n',
    encoding='utf-8',
)


def created_cli(**options_kw):
    ch2 = CodexCLI(cwd=str(scratch), tag='chat:t:1', model='gpt-5.5')
    ch2.cli_path = str(stub2)
    ch2.steer = True
    ch2.profile = 'naota'
    ch2.transport = 'ws'
    for key_name, val in options_kw.items():
        setattr(ch2, key_name, val)
    return ch2


def argv_journal():
    pth = scratch / 'argv.jsonl'
    rows_val = (
        [json.loads(xval) for xval in pth.read_text(encoding='utf-8').splitlines()]
        if pth.exists()
        else []
    )
    pth.unlink(missing_ok=True)
    return rows_val


async def drive(cli, sid, redirect_text=None, redirect_on='progress'):
    cred = si.INBOX.open(sid)
    evs_val = []
    try:
        async for ev_val in cli.query('làm báo cáo'):
            evs_val.append(ev_val)
            if redirect_text and ev_val['type'] == redirect_on:
                si.INBOX.put(sid, redirect_text)
    finally:
        remaining = si.INBOX.close(sid, token=cred)
    return evs_val, remaining


reads_val = []
si.INBOX.on_read = lambda sid, ids: reads_val.append(sid)

evs_val, remaining = asyncio.run(drive(created_cli(), 'web:a', 'kết thúc bằng BANANA'))
rows_val = argv_journal()
types = [exc['type'] for exc in evs_val]
last2 = next((exc for exc in evs_val if exc['type'] == 'final'), {})
verify(
    'app-server: session, progress, tool_call, text, final in order',
    types[0] == 'session'
    and 'progress' in types
    and types.index('progress')
    < types.index('tool_call')
    < types.index('text')
    < types.index('final'),
)
verify(
    'app-server: the message sent while the command ran reached the same turn',
    'BANANA' in last2.get('content', '') and remaining == [] and 'web:a' in reads_val,
)
argv_val = rows_val[0] if rows_val else []
verify(
    'app-server: started as app-server with the profile as -c, never -p',
    argv_val[-1:] == ['app-server']
    and '-p' not in argv_val
    and 'mcp_servers.naota.url="http://127.0.0.1:7777/hub/mcp"' in argv_val
    and 'mcp_servers.naota.http_headers.X-Naota-Mode="full"' in argv_val,
)
tstart = next(
    (ret['thread/start'] for ret in rows_val if isinstance(ret, dict) and 'thread/start' in ret), {}
)
verify(
    'app-server: model, sandbox and approval go in thread/start',
    tstart.get('model') == 'gpt-5.5'
    and tstart.get('sandbox') == 'danger-full-access'
    and tstart.get('approvalPolicy') == 'never',
)
tc = next((exc for exc in evs_val if exc['type'] == 'tool_call'), {})
verify(
    "app-server: a command reads like exec's (label, output)",
    tc.get('item', {}).get('type') == 'command_execution'
    and tc['item'].get('aggregated_output') == 'A\n',
)
verify(
    "app-server: a sub-agent's thread is not mixed into the answer",
    'SUB AGENT' not in last2.get('content', ''),
)
verify(
    'app-server: tokens of this turn add up',
    last2.get('tokens_in') == 15 and last2.get('tokens_out') == 5,
)
verify(
    'request context is distinct from turn sum',
    (last2.get('usage_telemetry') or {}).get('last_request_input') == 5,
)
verify(
    'usage notifications are labelled events',
    (last2.get('usage_telemetry') or {}).get('usage_event_count') == 2,
)

evs_val, remaining = asyncio.run(drive(created_cli(), 'web:b'))
argv_journal()
verify(
    'app-server: a turn with nothing sent meanwhile',
    any(exc.get('content') == 'DONE' for exc in evs_val if exc['type'] == 'final'),
)

# A lead-in before the command: shown live, left out of the answer, with or without `phase`.
for variant in ('phase', 'nophase'):
    os.environ['FAKE_LEADIN'] = variant
    evs_val, remaining = asyncio.run(drive(created_cli(), 'web:lead-' + variant))
    argv_journal()
    last2 = next((exc for exc in evs_val if exc['type'] == 'final'), {})
    displayed = ''.join(exc.get('content') or '' for exc in evs_val if exc['type'] == 'text')
    verify(
        f'app-server ({variant}): the lead-in is shown live but not in the answer',
        last2.get('content') == 'DONE' and 'Em tra danh sách' in displayed,
    )
del os.environ['FAKE_LEADIN']

os.environ['FAKE_REFUSE_STEER'] = '1'
evs_val, remaining = asyncio.run(drive(created_cli(), 'web:c', 'thêm bảng'))
del os.environ['FAKE_REFUSE_STEER']
argv_journal()
verify(
    'refused steer: the message comes back as a leftover for the next turn',
    [idx['text'] for idx in remaining] == ['thêm bảng'],
)

evs_val, remaining = asyncio.run(drive(created_cli(profile='khong-co'), 'web:d'))
rows_val = argv_journal()
verify(
    'fallback: an unreadable profile runs the turn on exec',
    any(exc.get('content') == 'EXEC PATH' for exc in evs_val if exc['type'] == 'final')
    and all('app-server' not in ret for ret in rows_val if isinstance(ret, list))
    and any('exec' in ret for ret in rows_val if isinstance(ret, list)),
)
evs_val, remaining = asyncio.run(drive(created_cli(session_id='dead'), 'web:e'))
rows_val = argv_journal()
verify(
    'fallback: a thread app-server cannot resume runs on exec',
    any(exc.get('content') == 'EXEC PATH' for exc in evs_val if exc['type'] == 'final')
    and any(isinstance(ret, list) and ret[-1:] == ['app-server'] for ret in rows_val)
    and any(isinstance(ret, list) and 'exec' in ret for ret in rows_val),
)


async def no_round():
    ch2 = created_cli()
    return [exc async for exc in ch2.query('x')]


evs_val = asyncio.run(no_round())
rows_val = argv_journal()
verify(
    'background work stays on exec',
    any(exc.get('content') == 'EXEC PATH' for exc in evs_val if exc['type'] == 'final')
    and not any(isinstance(ret, list) and 'app-server' in ret for ret in rows_val),
)

# == streamed text, instructions once, a warm process for the next turn ==
import warm_pool  # noqa: E402

os.environ['NAOTA_WARM_BUDGET_MB'] = '500'
os.environ['FAKE_NO_CMD'] = '1'
os.environ['FAKE_DELTA'] = '1'


async def turns_fn(*clis_val):
    output2 = []
    prev_val = None
    for idx, options_kw in enumerate(clis_val):
        ch2 = created_cli(**options_kw)
        if prev_val is not None and 'session_id' not in options_kw:
            ch2.session_id = prev_val.session_id
        output2.append((await drive(ch2, f'web:w{idx}'))[0])
        prev_val = ch2
    st_val = warm_pool.POOL.status()
    await warm_pool.POOL.close_all()
    return output2, st_val


(r1, r2), st_val = asyncio.run(
    turns_fn(
        {'instructions': 'LUAT NAOTA', 'warm_key': 'conv-w'},
        {'instructions': 'LUAT NAOTA', 'warm_key': 'conv-w'},
    )
)
rows_val = argv_journal()
spawns = [ret for ret in rows_val if isinstance(ret, list) and ret[-1:] == ['app-server']]
tstart = [
    ret['thread/start'] for ret in rows_val if isinstance(ret, dict) and 'thread/start' in ret
]
tturns = [ret['turn/start'] for ret in rows_val if isinstance(ret, dict) and 'turn/start' in ret]
verify(
    'deltas: the answer arrives piece by piece and is not sent again as a block',
    [exc['content'] for exc in r1 if exc['type'] == 'text'] == ['DO', 'NE'],
)
verify(
    'deltas: final still carries the whole answer',
    any(exc.get('content') == 'DONE' for exc in r1 if exc['type'] == 'final'),
)
verify(
    'instructions go once, as developerInstructions of thread/start',
    len(tstart) == 1 and tstart[0].get('developerInstructions') == 'LUAT NAOTA',
)
verify(
    'the message itself no longer carries the instructions',
    len(tturns) == 2 and all('LUAT NAOTA' not in json.dumps(tmv['input']) for tmv in tturns),
)
verify(
    'warm: the second turn runs on the same process (one spawn, no resume, two turns)',
    len(spawns) == 1
    and not any(isinstance(ret, dict) and 'thread/resume' in ret for ret in rows_val),
)
verify(
    'warm: the second turn says it was warm and has its own answer',
    any(exc.get('warm') for exc in r2 if exc['type'] == 'session')
    and any(exc.get('content') == 'DONE' for exc in r2 if exc['type'] == 'final'),
)
verify(
    'warm: the pool held one codex slot and served one hit',
    st_val['hits'] == 1 and st_val['admitted'] == 1,
)

(r1,), st_val = asyncio.run(turns_fn({'instructions': 'LUAT NAOTA', 'session_id': 'old-thread'}))
tturns = [
    ret['turn/start'] for ret in argv_journal() if isinstance(ret, dict) and 'turn/start' in ret
]
verify(
    'a thread from before the change (rules only in its first message) still gets them in front of the message',
    len(tturns) == 1
    and json.dumps(tturns[0]['input'], ensure_ascii=False).count('LUAT NAOTA') == 1,
)
verify(
    'a thread opened with developerInstructions is on record',
    codex_steer.carries_instructions('th1') and not codex_steer.carries_instructions('old-thread'),
)

(r1, r2), st_val = asyncio.run(
    turns_fn({'warm_key': 'conv-m'}, {'warm_key': 'conv-m', 'model': 'gpt-5.4'})
)
spawns = [ret for ret in argv_journal() if isinstance(ret, list) and ret[-1:] == ['app-server']]
verify(
    'warm: another model is another fingerprint, so the turn opens a new process', len(spawns) == 2
)

del os.environ['FAKE_NO_CMD']
(r1,), st_val = asyncio.run(turns_fn({'warm_key': 'conv-c'}))
argv_journal()
verify(
    'a turn that ran a shell command hands its process back (adoption on POSIX, Stop on Windows)',
    st_val['slots'] == [] and any(exc['type'] == 'final' for exc in r1),
)

os.environ['NAOTA_WARM_BUDGET_MB'] = '0'
os.environ['FAKE_NO_CMD'] = '1'
(r1,), st_val = asyncio.run(turns_fn({'warm_key': 'conv-z'}))
argv_journal()
verify(
    'budget 0 turns the pool off',
    st_val['slots'] == [] and any(exc['type'] == 'final' for exc in r1),
)
for key_name in ('NAOTA_WARM_BUDGET_MB', 'FAKE_NO_CMD', 'FAKE_DELTA'):
    os.environ.pop(key_name, None)

# == wiring ==
code_text = (SERVER / 'main.py').read_text(encoding='utf-8')
verify(
    'main: the web chat engine and the channel engine opt in',
    code_text.count('ccli.steer = True') == 2,
)
verify(
    'main: Codex turns stay live unless the switch is off',
    'if not codex_steer.enabled():' in code_text
    and '(prov == "openai-oauth" and not codex_steer.enabled())' in code_text,
)
for handle in ('codex_steer.py',):
    verify(
        f'no long dashes in {handle}',
        not any(ch2 in (SERVER / handle).read_text(encoding='utf-8') for ch2 in '–\u2014'),
    )


# == the real Codex CLI against a fake Responses endpoint ==
def real_codex_fn() -> None:
    exe_val = shutil.which('codex')
    if not exe_val:
        print('skip real Codex CLI: not installed')
        return
    try:
        ver_val = subprocess.run(
            [exe_val, '--version'], capture_output=True, text=True, timeout=20
        ).stdout
    except Exception as exc:
        print(f'skip real Codex CLI: {exc}')
        return
    calls_in = []

    class H(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *a) -> None:
            pass

        def do_GET(self) -> None:
            content2 = b'{"data": [], "models": []}'
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(content2)))
            self.end_headers()
            self.wfile.write(content2)

        def do_POST(self) -> None:
            req_val = json.loads(
                self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}'
            )
            calls_in.append(req_val)
            incoming = req_val.get('input') or []
            utilities = [tmv.get('name') or tmv.get('type') for tmv in req_val.get('tools') or []]
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('Connection', 'close')
            self.end_headers()

            def sse_fn(ev_val) -> None:
                self.wfile.write(
                    f"event: {ev_val['type']}\ndata: {json.dumps(ev_val)}\n\n".encode()
                )

            sse_fn({'type': 'response.created', 'response': {'id': f'r{len(calls_in)}'}})
            if not any(idx.get('type') == 'function_call_output' for idx in incoming):
                label2 = next(
                    (tmv for tmv in ('exec_command', 'shell_command', 'shell') if tmv in utilities),
                    'shell',
                )
                params2 = (
                    {'cmd': 'sleep 3; echo A'}
                    if label2 == 'exec_command'
                    else {'command': 'sleep 3; echo A'}
                    if label2 == 'shell_command'
                    else {'command': ['bash', '-lc', 'sleep 3; echo A']}
                )
                entry = {
                    'type': 'function_call',
                    'name': label2,
                    'arguments': json.dumps(params2),
                    'call_id': 'c1',
                    'id': 'fc1',
                }
            else:
                text = 'DONE' + (' BANANA' if 'BANANA' in json.dumps(incoming) else '')
                entry = {
                    'type': 'message',
                    'role': 'assistant',
                    'id': 'm1',
                    'content': [{'type': 'output_text', 'text': text, 'annotations': []}],
                }
            sse_fn({'type': 'response.output_item.done', 'output_index': 0, 'item': entry})
            sse_fn(
                {
                    'type': 'response.completed',
                    'response': {
                        'id': f'r{len(calls_in)}',
                        'usage': {
                            'input_tokens': 10,
                            'input_tokens_details': {'cached_tokens': 0},
                            'output_tokens': 5,
                            'output_tokens_details': {'reasoning_tokens': 0},
                            'total_tokens': 15,
                        },
                    },
                }
            )
            self.wfile.flush()

    text_s = socket.socket()
    text_s.bind(('127.0.0.1', 0))
    net_port = text_s.getsockname()[1]
    text_s.close()
    backend = ThreadingHTTPServer(('127.0.0.1', net_port), H)
    threading.Thread(target=backend.serve_forever, daemon=True).start()
    os.environ['FAKE_KEY'] = 'x'
    ch2 = CodexCLI(cwd=str(scratch), tag='chat:real:1', model='gpt-5.5')
    ch2.cli_path = exe_val
    ch2.steer = True
    ch2.transport = 'ws'
    ch2.extra_config = [
        'model_provider="fake"',
        f'model_providers.fake.base_url="http://127.0.0.1:{net_port}/v1"',
        'model_providers.fake.name="fake"',
        'model_providers.fake.wire_api="responses"',
        'model_providers.fake.env_key="FAKE_KEY"',
    ]
    try:
        evs_val, remaining = asyncio.run(
            asyncio.wait_for(drive(ch2, 'web:real', 'kết thúc bằng BANANA'), 120)
        )
    finally:
        backend.shutdown()
    last2 = next((exc for exc in evs_val if exc['type'] == 'final'), {})
    print(f"real Codex CLI {ver_val.strip()}: {[exc['type'] for exc in evs_val]}")
    verify(
        'real Codex CLI: a message sent while a command runs joins the same turn',
        'BANANA' in last2.get('content', '') and remaining == [] and len(calls_in) == 2,
    )
    verify(
        "real Codex CLI: the command reads like exec's",
        any(
            exc['type'] == 'tool_call' and exc['item'].get('type') == 'command_execution'
            for exc in evs_val
        ),
    )


real_codex_fn()

print()
print('FAIL' if breaks else 'PASS', f'({len(breaks)} failed)')
raise SystemExit(1 if breaks else 0)
