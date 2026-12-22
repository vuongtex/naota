"""Remove inline reasoning blocks from an answer that arrives in small pieces.

Some models write their reasoning into the answer itself, between
``<think>`` or ``<thinking>`` and the matching closing tag. ``AnswerOnly``
takes the pieces in order and returns, for each one, the text that is safe to
show right away.
"""

import re

# re.ASCII is essential: without it IGNORECASE also equates a few non-ASCII
# letters (KELVIN SIGN, dotless i) with ASCII ones.
_FLAGS = re.IGNORECASE | re.ASCII
_OPENING = re.compile(r'<think(?:ing)?>', _FLAGS)
_CLOSING = re.compile(r'</think(?:ing)?>', _FLAGS)


def _unfinished(*tags: str) -> frozenset[str]:
    """Every non-empty proper prefix of the given lowercase tags."""
    return frozenset(tag[:n] for tag in tags for n in range(1, len(tag)))


_OPENING_STARTS = _unfinished('<think>', '<thinking>')
_CLOSING_STARTS = _unfinished('</think>', '</thinking>')
_LONGEST_START = max(map(len, _OPENING_STARTS | _CLOSING_STARTS))


def _pending_from(text: str, begin: int, starts: frozenset[str]) -> int:
    """Index where a possibly unfinished tag starts, or ``len(text)``.

    A tag contains ``<`` only as its first character, so the last ``<`` is the
    only place where a tag cut off by the end of the text can begin.
    """
    end = len(text)
    at = text.rfind('<', max(begin, end - _LONGEST_START))
    if at >= 0:
        tail = text[at:]
        # lower() is only trusted on ASCII; other letters never belong to a tag.
        if tail.isascii() and tail.lower() in starts:
            return at
    return end


class AnswerOnly:
    """Incremental filter that keeps the answer and drops the reasoning.

    Blocks do not nest: the first closing tag of either name ends the block.
    A closing tag outside a block is ordinary text.
    """

    __slots__ = ('_thinking', '_pending')

    def __init__(self) -> None:
        self._thinking = False
        # An unfinished tag from the end of the previous piece; a few
        # characters at most, never the reasoning itself.
        self._pending = ''

    def push(self, piece: str | None) -> str:
        """Take the next piece and return the text that can be shown now."""
        if not piece:
            return ''
        text = self._pending + piece
        shown = []
        pos = 0
        while True:
            tag = (_CLOSING if self._thinking else _OPENING).search(text, pos)
            if tag is None:
                break
            if not self._thinking:
                shown.append(text[pos : tag.start()])
            self._thinking = not self._thinking
            pos = tag.end()

        starts = _CLOSING_STARTS if self._thinking else _OPENING_STARTS
        cut = _pending_from(text, pos, starts)
        self._pending = text[cut:]
        if not self._thinking:
            shown.append(text[pos:cut])
        return ''.join(shown)

    def finish(self) -> str:
        """End the stream: return held ordinary text and reset the object.

        An unclosed block yields nothing.
        """
        rest = '' if self._thinking else self._pending
        self._thinking = False
        self._pending = ''
        return rest
