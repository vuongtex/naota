"""Scope: A tool-heavy Claude turn keeps the native thread on the next dashboard turn."""

import _paths  # noqa: F401
import json, os, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-context-websocket-')

from starlette.testclient import TestClient  # noqa: E402
import main  # noqa: E402

main.cfgmod.gate_active = lambda: False
main._apply_mcp = lambda *_a, **_k: None
resumed_ids = []


class FakeClaude:
    """Stands in for the SDK engine: records which thread id each turn starts from."""

    def __init__(self, **options) -> None:
        self.system_prompt = options.get('system_prompt')
        self.model = None
        self.session_id = None
        self.effort = None
        self.mcp_config = None

    def __getattr__(self, _missing):
        return None

    async def query(self, _prompt):
        resumed_ids.append(self.session_id)
        yield {'type': 'request_context', 'input_tokens': 160000}
        yield {'type': 'text', 'content': 'Hello'}
        yield {
            'type': 'final',
            'content': 'Hello',
            'session_id': 'claude-test-thread',
            'tokens_in': 1200000,
            'tokens_out': 3,
            'cost_usd': 0,
        }


main.claude_engine = lambda **options: FakeClaude(**options)
repo = main.get_store()
sess_id = repo.create_session(brain='brain', channel='web')
caller = TestClient(main.app, base_url='http://127.0.0.1')
headers = {'host': '127.0.0.1:7777', 'origin': 'http://127.0.0.1:7777'}

for note in ('First question', 'Second question'):
    with caller.websocket_connect('/ws', headers=headers) as sock:
        sock.send_text(json.dumps({'message': note, 'brain': 'brain', 'session_id': sess_id}))
        signal = json.loads(sock.receive_text())
        while signal.get('type') != 'turn_done':
            signal = json.loads(sock.receive_text())
    record = repo.get_session(sess_id)
    assert record['last_input_tokens'] == 1200000
    assert record['last_context_input_tokens'] == 160000
    assert record['last_context_provider'] == 'claude-code'

assert resumed_ids == [None, 'claude-test-thread'], resumed_ids
print('PASS: tool-heavy turns keep their Claude thread')
