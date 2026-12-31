"""Text from outside reaches a command-line engine as plain words, never as that program's syntax.

Claude Code reads a prompt before the model does: `@path` pulls the file in, `@server:uri` pulls an
MCP resource in, and a prompt that opens with "/" runs a command. It does so even in a run that is
denied the Read tool, so a customer who typed `@/etc/passwd` at a bot had that file placed in the
bot's context (reproduced on 2.1.358 with a customer bot's own options). Other command-line engines
have, or may grow, the same shortcuts.

Only words the owner typed in the chat box keep those shortcuts (`engine.owner_text`, set by
routes/web_chat.py). Every other run is covered without having to ask: bots, webhooks, reminders,
loops, tasks, results of background work.

Claude Code looks for its syntax in the LAST text block of a message only, so the text travels in an
earlier block and a fixed line closes the message; the model reads the text unchanged. On top of
that, and as the only layer on the other engines, an `@` in front of something that looks like a
path is parted from it by a space. Handles (@ten_shop) and email addresses stay as written."""

from __future__ import annotations

import os
import re

END_LINE = '(End of the message.)'
_OPENING_LINE = 'Message:\n'
# Same words wherever they stand: a letter, digit or "/" before "@" means an address or a link.
_MENTION = re.compile(r'(?<![\w/@%+.\-])@(?=("[^"\n]*|\S+))')
_PATH_START = ('"', "'", '`', '~', '.', '/', '\\', '%', '$')
_TRAILING = ' .,;:!?)]}>"\'`'


def _is_command(text: str) -> bool:
    return text.lstrip().startswith('/')


def _path_like(token: str, cwd) -> bool:
    if token.startswith(_PATH_START):
        return True
    name = token.rstrip(_TRAILING)
    if any(mark in name for mark in '/\\:'):
        return True
    try:
        return bool(name) and len(name) < 256 and os.path.exists(os.path.join(cwd or '.', name))
    except (OSError, ValueError):
        return False


def part_paths(text: str, cwd=None) -> str:
    """`text` with a space between an "@" and the path right after it."""
    if '@' not in text:
        return text
    return _MENTION.sub(lambda m: '@ ' if _path_like(m.group(1), cwd) else '@', text)


def _owner_split(engine, prompt: str):
    """(what Naota put in front, the owner's own words and what follows), or None when nobody typed."""
    typed = str(getattr(engine, 'owner_text', '') or '')
    at = prompt.rfind(typed) if typed.strip() else -1
    return None if at < 0 else (prompt[:at], prompt[at:])


def _closed(blocks: list) -> list:
    last = blocks[-1] if blocks else None
    if isinstance(last, dict) and last.get('type') == 'text' and last.get('text') != END_LINE:
        return [*blocks, {'type': 'text', 'text': END_LINE}]
    return blocks


def for_claude(engine, prompt):
    """What to send Claude Code for `prompt` (a string or content blocks). A prompt with nothing in it
    that could be syntax comes back as it is."""
    cwd = getattr(engine, 'cwd', None)
    if isinstance(prompt, list):
        blocks = [
            {**block, 'text': part_paths(str(block.get('text') or ''), cwd)}
            if isinstance(block, dict) and block.get('type') == 'text' and block.get('text') else block
            for block in prompt
        ]
        return _closed(blocks)
    if not isinstance(prompt, str):
        return prompt
    split = _owner_split(engine, prompt)
    if split:
        head, typed = split
        if '@' not in head:
            return prompt
        # A line break keeps an opening "/" the plain text it was behind Naota's own lines.
        typed = '\n' + typed if _is_command(typed) else typed
        return [{'type': 'text', 'text': part_paths(head, cwd)}, {'type': 'text', 'text': typed}]
    if '@' in prompt or _is_command(prompt):
        return _closed([{'type': 'text', 'text': part_paths(prompt, cwd)}])
    return prompt


def for_cli(engine, prompt):
    """The same prompt for Codex, Grok Build and Antigravity, which take one string."""
    if not isinstance(prompt, str):
        return prompt
    cwd = getattr(engine, 'cwd', None)
    split = _owner_split(engine, prompt)
    if split:
        return part_paths(split[0], cwd) + split[1]
    text = part_paths(prompt, cwd)
    return _OPENING_LINE + text if _is_command(text) else text


def install() -> bool:
    """Wrap ClaudeSDK.query once. A trial profile sends its recorded prompt as it is."""
    import functools

    import claude_sdk_engine

    engine_class = claude_sdk_engine.ClaudeSDK
    if getattr(engine_class, '_plain_outside_text', False):
        return True
    base_query = engine_class.query

    @functools.wraps(base_query)
    async def query(self, prompt):
        if getattr(self, 'trial_profile', None) is None:
            prompt = for_claude(self, prompt)
        source = base_query(self, prompt)
        try:
            async for event in source:
                yield event
        finally:
            await source.aclose()

    engine_class.query = query
    engine_class._plain_outside_text = True
    return True
