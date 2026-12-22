"""Place prompt-cache breakpoints (`cache_control`) on requests for Claude models.

Every function returns new containers and never edits its input: callers keep the
same message lists for many turns, and marks leaking into them would pile up past
the API limit. Anything not marked is shared with the input, not copied.
"""

from __future__ import annotations

from typing import Any

MAX_MARKS = 4  # hard API limit per request: tools + system + messages
TAIL_MESSAGES = 3  # how many closing messages of a chat get a mark

_UNMARKABLE = ('thinking', 'redacted_thinking')


def _new_mark(long: bool = False) -> dict:
    return {'type': 'ephemeral', 'ttl': '1h'} if long else {'type': 'ephemeral'}


def _has_mark(block: Any) -> bool:
    # An explicit null is how some clients spell "no mark".
    return isinstance(block, dict) and block.get('cache_control') is not None


def _is_long(block: dict) -> bool:
    mark = block['cache_control']
    return isinstance(mark, dict) and mark.get('ttl') == '1h'


def _markable(block: Any) -> bool:
    if not isinstance(block, dict) or block.get('type') in _UNMARKABLE:
        return False
    if block.get('type') == 'text':
        text = block.get('text')
        return isinstance(text, str) and text != ''
    return True


def _find_spot(content: Any) -> int | None:
    """Index of the last block that may carry a mark; a plain string is block 0."""
    if isinstance(content, str):
        return 0 if content else None
    if isinstance(content, list):
        for i in range(len(content) - 1, -1, -1):
            if _markable(content[i]):
                return i
    return None


def _mark_at(content: str | list, spot: int, mark: dict) -> list:
    """Copy of `content` with `mark` on block `spot`; other blocks are shared."""
    if isinstance(content, str):
        return [{'type': 'text', 'text': content, 'cache_control': mark}]
    blocks = list(content)
    blocks[spot] = {**blocks[spot], 'cache_control': mark}
    return blocks


def _content_of(message: Any) -> Any:
    return message.get('content') if isinstance(message, dict) else None


def mark_chat_request(payload: dict, ttl: str = '5m') -> dict:
    """Mark the system prompt and the last three messages of a tool-free chat.

    Marks already present are kept and counted, and new ones never break the rule
    that 1-hour marks come before 5-minute marks.
    """
    if not isinstance(payload, dict):
        return payload
    out = dict(payload)
    messages = payload.get('messages')
    if isinstance(messages, list):
        messages = out['messages'] = list(messages)
    else:
        messages = []

    # Sections in the order the API reads them: tools, system, then each message.
    # A (section, block) pair is therefore a sortable position in the prompt.
    sections = [payload.get('tools'), payload.get('system')]
    sections += [_content_of(m) for m in messages]
    short_at, long_at = [], []
    for s, content in enumerate(sections):
        if isinstance(content, list):
            for b, block in enumerate(content):
                if _has_mark(block):
                    (long_at if _is_long(block) else short_at).append((s, b))
    room = MAX_MARKS - len(short_at) - len(long_at)
    first_short = min(short_at, default=None)
    last_long = max(long_at, default=None)

    # Most valuable first: newest message, system, then the older closing messages.
    first_message, end = 2, len(sections)
    tail = list(range(end - 1, max(first_message, end - TAIL_MESSAGES) - 1, -1))
    for s in tail[:1] + [1] + tail[1:]:
        if room <= 0:
            break
        content = sections[s]
        spot = _find_spot(content)
        if spot is None or (isinstance(content, list) and _has_mark(content[spot])):
            continue
        here = (s, spot)
        if first_short is not None and first_short < here:
            long = False
        elif last_long is not None and last_long > here:
            long = True
        else:
            long = ttl == '1h'
        marked = _mark_at(content, spot, _new_mark(long))
        if s == 1:
            out['system'] = marked
        else:
            i = s - first_message
            messages[i] = {**messages[i], 'content': marked}
        room -= 1
    return out


def mark_newest_turn(turns: list) -> list:
    """Put one 5-minute mark on the last message of a tool-calling loop.

    One is enough: a round adds only an assistant message and a results message,
    so the API's look-back from here reaches what the previous round wrote.
    """
    out = list(turns or ())
    content = _content_of(out[-1]) if out else None
    spot = _find_spot(content)
    if spot is None or (isinstance(content, list) and _has_mark(content[spot])):
        return out
    out[-1] = {**out[-1], 'content': _mark_at(content, spot, _new_mark())}
    return out


def mark_openrouter_system(messages: list) -> list:
    """Put one 5-minute mark on the first system message holding plain text."""
    out = list(messages or ())
    for i, message in enumerate(out):
        if not isinstance(message, dict) or message.get('role') != 'system':
            continue
        content = message.get('content')
        if isinstance(content, str) and content:
            out[i] = {**message, 'content': _mark_at(content, 0, _new_mark())}
            break
        if isinstance(content, list) and any(map(_has_mark, content)):
            break  # already handled: a second call must not mark the next one
    return out
