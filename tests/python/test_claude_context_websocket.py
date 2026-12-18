"""A tool-heavy Claude turn keeps the native thread on the next dashboard turn."""

from _paths import SERVER  # noqa: F401
import json
import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-context-websocket-')

import main  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

main.cfgmod.gate_active = lambda: False
main._apply_mcp = lambda *args, **kwargs: None
continued = []


class FakeClaude:
    def __init__(self, **kwargs) -> None:
        self.system_prompt = kwargs.get('system_prompt')
        self.model = self.session_id = self.effort = self.mcp_config = None

    def __getattr__(self, name) -> None:
        return None

    async def query(self, prompt):
        continued.append(self.session_id)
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


main.claude_engine = lambda **kwargs: FakeClaude(**kwargs)
repo = main.get_store()
sess_id = repo.create_session(brain='brain', channel='web')
caller = TestClient(main.app, base_url='http://127.0.0.1')
headers = {'host': '127.0.0.1:7777', 'origin': 'http://127.0.0.1:7777'}

for note in ('First question', 'Second question'):
    with caller.websocket_connect('/ws', headers=headers) as sock:
        sock.send_text(json.dumps({'message': note, 'brain': 'brain', 'session_id': sess_id}))
        while True:
            signal = json.loads(sock.receive_text())
            if signal.get('type') == 'turn_done':
                break
    record = repo.get_session(sess_id)
    assert record['last_input_tokens'] == 1200000
    assert record['last_context_input_tokens'] == 160000
    assert record['last_context_provider'] == 'claude-code'

assert continued == [None, 'claude-test-thread'], continued
print('PASS: tool-heavy turns keep their Claude thread')
