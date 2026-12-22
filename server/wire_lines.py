"""Lines of a streamed HTTP reply, ended only by CR, LF or CRLF.

httpx's own `aiter_lines` also breaks at U+2028, U+2029, U+0085 and a few control characters.
A provider may send those raw inside a JSON string; the event then fell into two broken halves
and its text vanished from the answer without any error.
"""

from __future__ import annotations

import re
from typing import AsyncIterator

_LINE_END = re.compile(r'\r\n|\r|\n')


async def wire_lines(reply) -> AsyncIterator[str]:
    """Yield each line of `reply` without its ending, as soon as that ending arrives."""
    if not hasattr(reply, 'aiter_text'):  # a stand-in reply that already serves lines
        async for line in reply.aiter_lines():
            yield line
        return
    unfinished: list[str] = []
    after_cr = False
    async for text in reply.aiter_text():
        # The line was handed out at the CR, so the LF of a CRLF cut in two adds nothing.
        if after_cr and text.startswith('\n'):
            text = text[1:]
            after_cr = False
        if not text:
            continue
        after_cr = text.endswith('\r')
        *complete, rest = _LINE_END.split(text)
        for line in complete:
            unfinished.append(line)
            yield ''.join(unfinished)
            unfinished.clear()
        if rest:
            unfinished.append(rest)
    if unfinished:
        yield ''.join(unfinished)
