"""A fake stdio MCP server that takes its time to start, like `npx -y <package>` on an empty cache.

Run as: `_slow_start_mcp_server.py --delay 2.0 --marker <dir> [--hang-list]`

What one process does, in order:
1. creates `<marker>/started.<pid>` at once;
2. sleeps for `--delay` seconds without reading stdin (npx would still be downloading here);
3. creates `<marker>/ready.<pid>` and from then on answers line-based JSON-RPC requests:
   `initialize`, `tools/list` (a single "echo" tool) and `tools/call`.

With `--hang-list` the server still completes `initialize` but leaves every `tools/list`
unanswered, so the client faces a server that truly hangs in the middle of a request.
The cold-install tests launch this script.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ECHO_TOOL = {
    'name': 'echo',
    'description': 'Echo a text back',
    'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}}},
}
HANDSHAKE = {
    'protocolVersion': '2025-06-18',
    'capabilities': {'tools': {}},
    'serverInfo': {'name': 'slow-start', 'version': '1'},
}
METHOD_NOT_FOUND = {'code': -32601, 'message': 'no'}


def mark_stage(folder, stage):
    """Leave an empty `<stage>.<pid>` file so the test can see how far this process got."""
    Path(folder, f'{stage}.{os.getpid()}').touch()


def write_reply(msg_id, body):
    line = {'jsonrpc': '2.0', 'id': msg_id}
    line.update(body)
    print(json.dumps(line), flush=True)


def reply_body(method, params, hang_list):
    """The `result` or `error` part of the reply, or None when the server must stay silent."""
    if method == 'initialize':
        return {'result': HANDSHAKE}
    if method == 'tools/list':
        if hang_list:
            return None
        return {'result': {'tools': [ECHO_TOOL]}}
    if method == 'tools/call':
        arguments = (params or {}).get('arguments') or {}
        text = arguments.get('text', '')
        return {'result': {'content': [{'type': 'text', 'text': f'echo: {text}'}]}}
    return {'error': METHOD_NOT_FOUND}


def read_messages(stream):
    """Yield each JSON message from the stream, skipping empty lines and lines that do not parse."""
    for raw_line in stream:
        payload = raw_line.strip()
        if payload:
            try:
                yield json.loads(payload)
            except json.JSONDecodeError:
                pass


def run_server():
    parser = argparse.ArgumentParser()
    parser.add_argument('--delay', type=float, default=0.0)
    parser.add_argument('--marker', required=True)
    parser.add_argument('--hang-list', action='store_true')
    opts = parser.parse_args()

    mark_stage(opts.marker, 'started')
    time.sleep(opts.delay)
    mark_stage(opts.marker, 'ready')

    for message in read_messages(sys.stdin):
        msg_id = message.get('id')
        # A notification (no id) gets no reply, as JSON-RPC requires.
        if msg_id is not None:
            body = reply_body(message.get('method'), message.get('params'), opts.hang_list)
            if body is not None:
                write_reply(msg_id, body)


if __name__ == '__main__':
    run_server()
