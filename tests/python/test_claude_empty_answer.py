"""A Claude Code chat turn that ends with no words gets one more ask.

    python tests/run.py claude_empty_answer      (no network, fake Claude engine over the real WebSocket)

Case: a plain question in the dashboard chat came back as "(không có nội dung
trả về - thử lại hoặc đổi model)". Claude Code had ended the turn cleanly
without writing any text (no tool call, no error): the model sometimes stops
after its thinking alone. Naota now asks once more in the same thread; an error
or a plan limit is never retried, and an answer that has words is never asked
again."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-empty-answer-')

import main  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

breaks = []


def verify(name, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (('  [' + str(additional)[:300] + ']') if additional and not predicate else '')
    )
    if not predicate:
        breaks.append(name)


main.cfgmod.gate_active = lambda: False
caller = TestClient(main.app, base_url='http://127.0.0.1')
repo = main.get_store()
invocations = []
program_text = {'turns': []}


class FakeClaude:
    """Same contract as ClaudeSDK.query: text / final / error events. Each query
    plays the next scripted turn."""

    def __init__(self, **kw) -> None:
        self.system_prompt, self.model, self.session_id, self.effort = (
            kw.get('system_prompt'),
            None,
            None,
            None,
        )
        self.mcp_config = None

    def reset_session(self) -> None:
        self.session_id = None

    def __getattr__(
        self, name
    ) -> None:  # every other knob main sets (fast mode, MCP, hub...) is a no-op here
        return None

    async def query(self, prompt):
        invocations.append(
            {
                'prompt': prompt if isinstance(prompt, str) else str(prompt),
                'resume': self.session_id,
            }
        )
        for ev_val in program_text['turns'].pop(0) if program_text['turns'] else []:
            yield dict(ev_val)


main.claude_engine = lambda **kw: FakeClaude(**kw)
main._apply_mcp = lambda *a, **k: None


def round(text_val):
    sess_id = repo.create_session(brain='brain', channel='web')
    received = []
    with caller.websocket_connect(
        '/ws', headers={'host': '127.0.0.1:7777', 'origin': 'http://127.0.0.1:7777'}
    ) as sock:
        sock.send_text(json.dumps({'message': text_val, 'brain': 'brain', 'session_id': sess_id}))
        t0_val = time.time()
        while time.time() - t0_val < 20:
            mat = json.loads(sock.receive_text())
            received.append(mat)
            if mat.get('type') == 'turn_done':
                break
    return [mat for mat in received if mat.get('type') == 'response'], received


def last(text_val, sess_id='cs-1'):
    return {
        'type': 'final',
        'content': text_val,
        'session_id': sess_id,
        'tokens_in': 5,
        'tokens_out': 1,
        'cost_usd': 0,
    }


invocations.clear()
program_text['turns'] = [
    [last('')],
    [{'type': 'text', 'content': 'Do YouTube ạ.'}, last('Do YouTube ạ.')],
]
response_obj, _ = round('Là do composio hay do YouTube vậy')
verify('the turn reached the (fake) Claude engine', len(invocations) >= 1, invocations)
verify('an empty Claude turn is asked once more', len(invocations) == 2, invocations)
verify(
    'in the same thread (resumed), with the nudge',
    len(invocations) == 2
    and invocations[1]['resume'] == 'cs-1'
    and invocations[1]['prompt'] == main.EMPTY_ANSWER_NUDGE,
    invocations[1:],
)
verify(
    'the owner gets the answer, not an empty bubble',
    response_obj and response_obj[-1].get('content') == 'Do YouTube ạ.',
    response_obj,
)

invocations.clear()
program_text['turns'] = [[{'type': 'text', 'content': 'Chào anh.'}, last('Chào anh.')]]
response_obj, _ = round('chào')
verify(
    'an answer with words: one call only',
    len(invocations) == 1 and response_obj and response_obj[-1].get('content') == 'Chào anh.',
    invocations,
)

invocations.clear()
program_text['turns'] = [[{'type': 'error', 'content': 'Claude lỗi gì đó'}, last('')]]
response_obj, received = round('hỏi')
verify(
    'an engine error: no second ask (the error is already on screen)',
    len(invocations) == 1,
    invocations,
)
verify(
    'and the error reached the chat', any(mat.get('type') == 'error' for mat in received), received
)

invocations.clear()
program_text['turns'] = [[last('')], [last('')], [last('x')]]
response_obj, _ = round('hỏi lần nữa')
verify(
    'still empty: exactly one retry, then the old empty bubble',
    len(invocations) == 2 and response_obj and response_obj[-1].get('content') == '',
    invocations,
)

verify('no em dash in this file', chr(0x2014) not in open(__file__, encoding='utf-8').read())
if breaks:
    print(f'\nFAIL - test_claude_empty_answer: {len(breaks)}: ' + '; '.join(breaks))
    raise SystemExit(1)
print('\nOK - test_claude_empty_answer: all pass')
