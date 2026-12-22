"""Prompt caching in the API engine. Run by hand or in CI:

    python tests/run.py engine_cache

No API key and no network: only the cache_control marking logic is exercised.
- mark_newest_turn copies before marking, leaves the original conversation alone, and does
  not let markers pile up across tool rounds (Anthropic allows 4 breakpoints per request).
- mark_openrouter_system marks the OpenRouter system message (Claude models) without touching or_messages.
- _is_claude_model recognises the Claude family.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  (puts server/ on sys.path, see tests/python/_paths.py)
import json
import sys

from cache_marks import mark_chat_request, mark_newest_turn, mark_openrouter_system  # noqa: E402
from engine import _is_claude_model  # noqa: E402

failed_checks = []


def check(label, passed):
    print(('ok  ' if passed else 'FAIL ') + label)
    if not passed:
        failed_checks.append(label)


EPHEMERAL = {'type': 'ephemeral'}
ANTHROPIC_BREAKPOINT_LIMIT = 4


def count_markers(node):
    """How many cache_control keys appear anywhere inside a payload."""
    if isinstance(node, list):
        return sum(count_markers(item) for item in node)
    if isinstance(node, dict):
        own = 1 if 'cache_control' in node else 0
        return own + sum(count_markers(value) for value in node.values())
    return 0


def tool_round(call_id, tool_name='tool_a'):
    """The assistant tool call and the user tool result one round appends to a conversation."""
    return [
        {
            'role': 'assistant',
            'content': [{'type': 'tool_use', 'id': call_id, 'name': tool_name, 'input': {}}],
        },
        {
            'role': 'user',
            'content': [{'type': 'tool_result', 'tool_use_id': call_id, 'content': 'kq'}],
        },
    ]


# Part 1: mark_newest_turn on string content.
conversation = [{'role': 'user', 'content': 'câu hỏi'}]
marked = mark_newest_turn(conversation)
check('string: the last message gets a marker', count_markers(marked) == 1)
check('string: the original conversation is NOT changed', count_markers(conversation) == 0)
check('string: the text is preserved', marked[-1]['content'][0]['text'] == 'câu hỏi')

# Part 2: mark_newest_turn on list content (tool_result).
conversation = [{'role': 'user', 'content': 'hỏi'}, *tool_round('t1', tool_name='f')]
marked = mark_newest_turn(conversation)
check('list: exactly one marker', count_markers(marked) == 1)
check(
    'list: the marker sits on the last block of the last message',
    'cache_control' in marked[-1]['content'][-1],
)
check('list: the original conversation stays clean', count_markers(conversation) == 0)

# Part 3: simulated tool rounds. Markers must NOT accumulate; each request keeps <= 4 breakpoints.
system_text = 'system prompt dài' * 100
tools = [{'name': 'tool_a', 'input_schema': {}}, {'name': 'tool_b', 'input_schema': {}}]
tools[-1]['cache_control'] = dict(EPHEMERAL)  # anthropic_chat_with_mcp marks the tools once
conversation = [{'role': 'user', 'content': 'hỏi'}]
for round_no in range(5):  # five tool rounds in a row
    payload = {
        'messages': mark_newest_turn(conversation),
        'tools': tools,
        'system': [{'type': 'text', 'text': system_text, 'cache_control': dict(EPHEMERAL)}],
    }
    breakpoints = count_markers(payload)
    if breakpoints > ANTHROPIC_BREAKPOINT_LIMIT:
        check(f'round {round_no}: {breakpoints} breakpoints exceed the limit of 4', False)
        break
    # Pretend the model called a tool and the result came back, as in a real round.
    conversation.extend(tool_round(f't{round_no}'))
else:
    check('5 tool rounds: every request stays at <= 4 breakpoints (3)', True)
check(
    '5 tool rounds: the original conversation still has 0 markers', count_markers(conversation) == 0
)
check('the payload serializes to JSON', bool(json.dumps(payload)))

# Part 4: mark_openrouter_system.
or_messages = [
    {'role': 'system', 'content': 'sys dài'},
    {'role': 'user', 'content': 'hỏi'},
    {'role': 'assistant', 'content': 'đáp'},
]
result = mark_openrouter_system(or_messages)
check(
    'openrouter: the system message is marked',
    isinstance(result[0]['content'], list) and 'cache_control' in result[0]['content'][0],
)
check('openrouter: only one place is marked', count_markers(result) == 1)
check(
    'openrouter: the source messages are NOT changed (or_messages lives across turns)',
    isinstance(or_messages[0]['content'], str) and count_markers(or_messages) == 0,
)
check(
    'openrouter: user/assistant entries are the same objects',
    result[1] is or_messages[1] and result[2] is or_messages[2],
)
check(
    'openrouter: no system message means nothing changes',
    count_markers(mark_openrouter_system([{'role': 'user', 'content': 'x'}])) == 0,
)

# Part 5: _is_claude_model.
check('Claude through OpenRouter', _is_claude_model('anthropic/claude-sonnet-4-6'))
check('a name containing claude', _is_claude_model('claude-opus-4-8'))
check('gpt is not Claude', not _is_claude_model('openai/gpt-4o-mini'))
check('None is handled safely', not _is_claude_model(None))

# Part 6: mark_chat_request on a plain chat.
payload = {
    'system': 'sys',
    'messages': [
        {'role': 'user', 'content': 'a'},
        {'role': 'assistant', 'content': 'b'},
        {'role': 'user', 'content': 'c'},
    ],
}
source, payload = payload, mark_chat_request(payload)
check('plain chat: the request passed in is not changed', count_markers(source) == 0)
check('plain chat: system becomes a marked block', 'cache_control' in payload['system'][0])
check('plain chat: total breakpoints <= 4', count_markers(payload) <= ANTHROPIC_BREAKPOINT_LIMIT)
check(
    'plain chat: system and the three latest messages are marked',
    all('cache_control' in m['content'][-1] for m in payload['messages']),
)
photo = {'type': 'image', 'source': {}}
pictured = mark_chat_request(
    {'messages': [{'role': 'user', 'content': [photo, {'type': 'text', 'text': ''}]}]}
)
check(
    'an empty text block is never marked, the picture before it is',
    'cache_control' in pictured['messages'][0]['content'][0] and count_markers(pictured) == 1,
)
busy = {'tools': [dict(t, cache_control=dict(EPHEMERAL)) for t in tools], **source}
check('markers already there are counted in the limit', count_markers(mark_chat_request(busy)) == 4)

if failed_checks:
    print(f'\nFAIL - {len(failed_checks)} test: {failed_checks}')
    sys.exit(1)
print('\nOK - test_engine_cache: tất cả pass')
