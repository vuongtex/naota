"""Turn ordinary markdown into Telegram messages.

``telegram_markup`` renders markdown for ``parse_mode="MarkdownV2"`` and
``split_for_telegram`` cuts the markdown source into message-sized parts.

Both share one reader, ``_scan``. It walks the source a fixed number of times
and records *where* each construct sits (plain source offsets). The renderer
then prints the source from left to right with those offsets at hand, and the
splitter uses the same offsets to know which places must not be cut. The text
itself is never rewritten between the two steps, so no input can be mistaken
for internal data.
"""

from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from typing import Iterator, NamedTuple, Optional

__all__ = ['telegram_markup', 'split_for_telegram']

_SURROGATE = re.compile('[\ud800-\udfff]')
_TICKS = re.compile('`+')
_BRACKET_OR_EOL = re.compile(r'[\[\]\n]')
_STARS_OR_EOL = re.compile(r'\*{2,}|\n+')
_URL_STOP = re.compile(r'[()\s]')
_HEADING = re.compile(r'^#{1,6}[ \t]+', re.M)
_LANGUAGE = re.compile(r'[A-Za-z0-9_+#.\-]{1,40}')
_DOTTED_HOST = re.compile('[A-Za-z0-9\u0080-\U0010ffff]\\.[A-Za-z0-9\u0080-\U0010ffff]')
_INK = re.compile(r'\S')
_SPACES = re.compile(r'\s+')
_WORD = re.compile(r'\S+')
_ASTRAL = re.compile('[\U00010000-\U0010ffff]')
_LINE_SYNTAX = re.compile(r' {0,3}`{3}|#{1,6}[ \t]')

_TEXT_ESCAPES = {ord(c): '\\' + c for c in '\\_*[]()~`>#+-=|{}.!'}
_CODE_ESCAPES = {ord(c): '\\' + c for c in '\\`'}
_URL_ESCAPES = {ord(c): '\\' + c for c in '\\)'}

Span = tuple[int, int]


class _Code(NamedTuple):
    start: int
    end: int
    ticks: int


class _Link(NamedTuple):
    start: int
    end: int
    label_end: int
    codes: list[_Code]
    bolds: list[Span]


class _Fence(NamedTuple):
    start: int
    end: int
    ticks: int
    language: str
    info: int  # just after the opening backticks
    content: int  # first offset that is code (rest of the opening line, or body)
    body: int  # first offset after the opening line
    body_end: int
    first_ink: int
    last_ink: int

    @property
    def opener(self) -> str:
        return '`' * self.ticks + self.language + '\n'

    @property
    def closer(self) -> str:
        return '\n' + '`' * self.ticks


class _Heading(NamedTuple):
    start: int
    content: int
    content_end: int
    end: int  # start of the line break, the fence or the end of the text


class _Doc(NamedTuple):
    fences: list[_Fence]
    codes: list[_Code]  # outside link labels
    literals: list[Span]  # backtick clusters holding only blanks: shown as typed
    links: list[_Link]
    bolds: list[Span]  # (offset of opening pair, offset after closing pair)
    headings: list[_Heading]


# Reading


def _clean(text: object) -> str:
    if text is None:
        return ''
    source = text if isinstance(text, str) else str(text)
    source = source.replace('\0', '')
    source = _SURROGATE.sub('\ufffd', source)
    return source.replace('\r\n', '\n').replace('\r', '\n')


def _blank(text: str) -> bool:
    return not text or text.isspace()


def _opens_line(source: str, at: int) -> bool:
    """True when only up to three spaces sit between the line start and at."""
    for _ in range(3):
        if at > 0 and source[at - 1] == ' ':
            at -= 1
    return at == 0 or source[at - 1] == '\n'


def _read_fence(source: str, start: int, ticks: int, eol: int, body_end: int, end: int) -> Optional[_Fence]:
    """Describe the fence, or return None when it holds no visible code."""
    info = start + ticks
    language = ''
    content = eol + 1
    word = _WORD.search(source, info, eol)
    if word:
        content = word.start()
        if word.end() - word.start() <= 40 and _LANGUAGE.fullmatch(word.group()):
            language = word.group()
            rest = _INK.search(source, word.end(), eol)
            content = rest.start() if rest else eol + 1
    first = _INK.search(source, content, body_end)
    if not first:
        return None
    last = content + len(source[content:body_end].rstrip()) - 1
    return _Fence(start, end, ticks, language, info, content, eol + 1, body_end, first.start(), last)


def _scan_backticks(source: str) -> tuple[list[_Fence], list[_Code], list[Span]]:
    runs = [m.span() for m in _TICKS.finditer(source)]
    count = len(runs)

    # For every run: the next run of the same length, and of at least its length.
    same: list[int] = [count] * count
    longer: list[int] = [count] * count
    latest: dict[int, int] = {}
    stack: list[int] = []
    for i in range(count - 1, -1, -1):
        size = runs[i][1] - runs[i][0]
        same[i] = latest.get(size, count)
        latest[size] = i
        while stack and runs[stack[-1]][1] - runs[stack[-1]][0] < size:
            stack.pop()
        if stack:
            longer[i] = stack[-1]
        stack.append(i)

    fences: list[_Fence] = []
    codes: list[_Code] = []
    literals: list[Span] = []
    total = len(source)
    eol = -1
    i = 0
    while i < count:
        start, end = runs[i]
        if eol < end:
            eol = source.find('\n', end)
            if eol < 0:
                eol = total
        following = runs[i + 1][0] if i + 1 < count else total
        if end - start >= 3 and eol < total and following >= eol:
            close = longer[i]
            if close < count:
                shut, stop = runs[close]
                fence = _read_fence(source, start, end - start, eol, shut, stop)
                if fence:
                    fences.append(fence)
                else:
                    literals.append((start, stop))
                i = close + 1
                continue
            if _opens_line(source, start):
                fence = _read_fence(source, start, end - start, eol, total, total)
                if fence:
                    fences.append(fence)
                    break
        else:
            close = same[i]
            if close < count and runs[close][0] < eol:
                shut, stop = runs[close]
                if _blank(source[end:shut]):
                    literals.append((start, stop))
                else:
                    codes.append(_Code(start, stop, end - start))
                i = close + 1
                continue
        i += 1
    return fences, codes, literals


def _address_close(source: str, start: int, limit: int) -> int:
    """Offset of the bracket closing a link address, or -1."""
    depth = 0
    at = start
    while True:
        stop = _URL_STOP.search(source, at, limit)
        if not stop:
            return -1
        char = stop.group()
        if char == '(':
            depth += 1
            if depth > 1:
                return -1
        elif char == ')':
            if depth == 0:
                return stop.start()
            depth -= 1
        else:
            return -1
        at = stop.end()


def _host_is_public(url: str) -> bool:
    authority = re.split(r'[/?#]', url.split('://', 1)[1], maxsplit=1)[0]
    host = authority.rpartition('@')[2]
    if host.startswith('['):
        return False
    return bool(_DOTTED_HOST.search(host.partition(':')[0]))


def _scan_links(source: str, fences: list[_Fence], codes: list[_Code]) -> tuple[list[_Link], list[_Code]]:
    """Find links; also return the inline codes that are not inside a label."""
    solid: list[tuple[int, int, int]] = [(f.start, f.end, -1) for f in fences]
    solid += [(c.start, c.end, i) for i, c in enumerate(codes)]
    solid.sort()
    solid.append((len(source) + 1, len(source) + 1, -1))

    links: list[_Link] = []
    outside: list[_Code] = []
    kept = 0  # codes before this index are already filed
    k = 0
    label = -1
    label_code = 0
    skip_to = 0
    for m in _BRACKET_OR_EOL.finditer(source):
        at = m.start()
        if at < skip_to:
            continue
        while solid[k][1] <= at:
            if solid[k][2] < 0:
                label = -1  # a code block always ends the line it opens on
            k += 1
        if solid[k][0] <= at:
            continue
        char = m.group()
        if char == '\n':
            label = -1
        elif char == '[':
            if label < 0:
                label = at
                label_code = k
        else:
            start, label = label, -1
            if start < 0 or not source.startswith(('(http://', '(https://'), at + 1):
                continue
            if _blank(source[start + 1 : at]):
                continue
            close = _address_close(source, at + 2, min(solid[k][0], len(source)))
            if close < 0 or not _host_is_public(source[at + 2 : close]):
                continue
            inner = [codes[solid[x][2]] for x in range(label_code, k)]
            if inner:
                first = solid[label_code][2]
                outside += codes[kept:first]
                kept = first + len(inner)
            bolds = _pair_stars(source, start + 1, at, [(c.start, c.end) for c in inner])
            links.append(_Link(start, close + 1, at, inner, bolds))
            skip_to = close + 1
    outside += codes[kept:]
    return links, outside


def _pair_stars(source: str, start: int, end: int, solid: list[Span]) -> list[Span]:
    """Pair runs of two or more stars, line by line, ignoring solid spans."""
    pairs: list[Span] = []
    opener = -1  # offset after the opening run, or -1
    k = 0
    for m in _STARS_OR_EOL.finditer(source, start, end):
        at, stop = m.span()
        while k < len(solid) and solid[k][1] <= at:
            if source.find('\n', *solid[k]) >= 0:
                opener = -1  # a code block ends the line it opens on
            k += 1
        if k < len(solid) and solid[k][0] <= at:
            continue
        if source[at] == '\n':
            opener = -1
        elif opener < 0 or source[opener:at].isspace():
            opener = stop
        else:
            pairs.append((opener - 2, at + 2))
            opener = stop if stop - at >= 4 else -1
    return pairs


def _scan_headings(source: str, fences: list[_Fence], literals: list[Span]) -> list[_Heading]:
    blocks: list[Span] = [(f.start, f.end) for f in fences]
    blocks += [s for s in literals if '\n' in source[s[0] : s[1]]]
    blocks.sort()
    headings: list[_Heading] = []
    k = 0
    for m in _HEADING.finditer(source):
        start = m.start()
        while k < len(blocks) and blocks[k][1] <= start:
            k += 1
        if k < len(blocks) and blocks[k][0] <= start:
            continue
        end = source.find('\n', m.end())
        if end < 0:
            end = len(source)
        stopped = k < len(blocks) and blocks[k][0] < end
        if stopped:
            end = blocks[k][0]
        ink = _INK.search(source, m.end(), end)
        if not ink:
            continue
        content_end = end
        if not stopped:
            content_end = ink.start() + len(source[ink.start() : end].rstrip())
        headings.append(_Heading(start, ink.start(), content_end, end))
    return headings


def _scan(source: str) -> _Doc:
    fences, all_codes, literals = _scan_backticks(source)
    links, codes = _scan_links(source, fences, all_codes)
    solid = [(f.start, f.end) for f in fences]
    solid += [(c.start, c.end) for c in codes]
    solid += [(x.start, x.end) for x in links]
    solid.sort()
    bolds = _pair_stars(source, 0, len(source), solid)
    return _Doc(fences, codes, literals, links, bolds, _scan_headings(source, fences, literals))


# Printing


def _plain(text: str) -> str:
    return text.translate(_TEXT_ESCAPES)


def _code_text(source: str, code: _Code) -> str:
    return source[code.start + code.ticks : code.end - code.ticks]


def _print_fence(source: str, fence: _Fence) -> str:
    code = source[fence.body : fence.body_end]
    if code.endswith('\n'):
        code = code[:-1]
    if fence.content < fence.body:
        first_line = source[fence.content : fence.body - 1].rstrip()
        code = first_line + '\n' + code if code else first_line
    return '```' + fence.language + '\n' + code.translate(_CODE_ESCAPES) + '```'


def _print_link(source: str, link: _Link, in_bold: bool) -> str:
    # In a label, code loses its backticks, and an enclosing bold absorbs ours.
    star = '' if in_bold else '*'
    atoms: list[tuple[int, int, str]] = []
    for code in link.codes:
        atoms.append((code.start, code.end, _plain(_code_text(source, code))))
    for start, end in link.bolds:
        atoms.append((start, start + 2, star))
        atoms.append((end - 2, end, star))
    atoms.sort()
    out = ['[']
    at = link.start + 1
    for start, end, shown in atoms:
        out.append(_plain(source[at:start]))
        out.append(shown)
        at = end
    out.append(_plain(source[at : link.label_end]))
    url = source[link.label_end + 2 : link.end - 1]
    out.append('](' + url.translate(_URL_ESCAPES) + ')')
    return ''.join(out)


_FENCE, _CODE, _LINK, _MARK, _HEAD_ON, _HEAD_OFF = range(6)


def _atoms(doc: _Doc) -> Iterator[tuple[int, int, int, int]]:
    """(start, end, kind, index or switch) of everything that is not plain text."""
    for i, fence in enumerate(doc.fences):
        yield fence.start, fence.end, _FENCE, i
    for i, code in enumerate(doc.codes):
        yield code.start, code.end, _CODE, i
    for i, link in enumerate(doc.links):
        yield link.start, link.end, _LINK, i
    for start, end in doc.bolds:
        yield start, start + 2, _MARK, 1
        yield end - 2, end, _MARK, 0
    for head in doc.headings:
        yield head.start, head.content, _HEAD_ON, 0
        yield head.content_end, head.end, _HEAD_OFF, 0


def telegram_markup(text: object) -> str:
    """Render markdown as text for Telegram's MarkdownV2 parse mode."""
    source = _clean(text)
    if not source:
        return ''
    doc = _scan(source)

    out: list[str] = []
    strong: list[str] = []  # the bold stretch being collected
    strong_ink = False
    in_heading = False
    in_pair = False

    def end_strong() -> None:
        nonlocal strong_ink
        if strong_ink:
            out.append('*')
            out.extend(strong)
            out.append('*')
        else:
            out.extend(strong)
        strong.clear()
        strong_ink = False

    at = 0
    for start, end, kind, value in sorted(_atoms(doc)):
        bold = in_heading or in_pair
        if at < start:
            piece = source[at:start]
            if bold:
                strong.append(_plain(piece))
                strong_ink = strong_ink or not piece.isspace()
            else:
                out.append(_plain(piece))
        at = end
        if kind == _MARK:
            in_pair = value == 1
            if not in_heading:
                end_strong()
        elif kind == _LINK:
            shown = _print_link(source, doc.links[value], bold)
            if bold:
                strong.append(shown)
                strong_ink = True
            else:
                out.append(shown)
        elif kind == _CODE:
            end_strong()
            body = _code_text(source, doc.codes[value])
            out.append('`' + body.translate(_CODE_ESCAPES) + '`')
        elif kind == _FENCE:
            out.append(_print_fence(source, doc.fences[value]))
        elif kind == _HEAD_ON:
            in_heading = True
        else:
            in_heading = False
            end_strong()
    out.append(_plain(source[at:]))
    return ''.join(out)


# Splitting


class _Ruler:
    """Measures stretches of the source in UTF-16 units."""

    def __init__(self, source: str) -> None:
        self._total = len(source)
        self._wide = [m.start() for m in _ASTRAL.finditer(source)]

    def units(self, start: int, end: int) -> int:
        wide = self._wide
        if not wide:
            return end - start
        return end - start + bisect_left(wide, end) - bisect_left(wide, start)

    def reach(self, start: int, room: int) -> int:
        """Largest offset such that the stretch from start fits in room."""
        high = min(self._total, start + max(room, 0))
        if not self._wide:
            return high
        low = min(self._total, start + max(room, 0) // 2)
        while low < high:
            middle = (low + high + 1) // 2
            if self.units(start, middle) <= room:
                low = middle
            else:
                high = middle - 1
        return low


class _Spans:
    """Sorted spans that do not overlap; answers which one a cut would break."""

    def __init__(self, spans: list[Span]) -> None:
        self._starts = [s for s, _ in spans]
        self._ends = [e for _, e in spans]

    def index(self, cut: int) -> int:
        i = bisect_left(self._starts, cut) - 1
        return i if i >= 0 and cut < self._ends[i] else -1

    def start(self, cut: int) -> int:
        i = self.index(cut)
        return self._starts[i] if i >= 0 else -1


def _outermost(spans: list[Span]) -> list[Span]:
    result: list[Span] = []
    for start, end in sorted(spans, key=lambda s: (s[0], -s[1])):
        if not result or start >= result[-1][1]:
            result.append((start, end))
    return result


class _Cut(NamedTuple):
    end: int  # the part stops here
    resume: int  # the next part starts here
    closer: str = ''  # fence added to the part
    inside: Optional[_Fence] = None  # code block that the next part continues


class _Splitter:
    def __init__(self, source: str, size: int) -> None:
        self.source = source
        self.size = size
        self.ruler = _Ruler(source)
        self._at = 0  # start of the part being cut
        self._ink = 0  # its first visible character
        doc = _scan(source)

        # A code block is continued across parts unless its fences cost too much.
        self.fences = [f for f in doc.fences if 4 * (len(f.opener) + len(f.closer)) <= size]
        self.fence_at = _Spans([(f.start, f.end) for f in self.fences])

        kinds: list[list[Span]] = [
            doc.bolds,
            [(x.start, x.end) for x in doc.links],
            [(c.start, c.end) for c in doc.codes],
            [b for x in doc.links for b in x.bolds],
            [(c.start, c.end) for x in doc.links for c in x.codes],
            doc.literals,
        ]
        short: list[Span] = []
        self.long: list[_Spans] = []
        for spans in kinds:
            big: list[Span] = []
            for span in spans:
                (short if self._is_short(span) else big).append(span)
            if big:
                self.long.append(_Spans(big))
        # A long heading may be cut between words, a short one stays whole.
        short += [s for s in ((h.start, h.content_end) for h in doc.headings) if self._is_short(s)]
        self.short = _Spans(_outermost(short))

    def _is_short(self, span: Span) -> bool:
        return 4 * self.ruler.units(*span) < self.size

    def parts(self) -> list[str]:
        source, ruler = self.source, self.ruler
        total = len(source)
        stop = len(source.rstrip())
        if self.fences and self.fences[-1].end == total:
            # A fence left open needs the line break after its opening line.
            stop = max(stop, self.fences[-1].body)
        result: list[str] = []
        at = 0
        inside: Optional[_Fence] = None
        while at < stop:
            opener = inside.opener if inside else ''
            room = self.size - len(opener)
            if ruler.units(at, total) <= room:
                result.append(opener + source[at:])
                break
            if ruler.units(at, stop) <= room:
                result.append(opener + source[at:stop])
                break
            jump = self._skip_blanks(at, room, inside)
            if jump:
                at, inside = jump
                continue
            cut = self._choose(at, room, inside)
            result.append(opener + source[at : cut.end] + cut.closer)
            at, inside = cut.resume, cut.inside
        return result

    def _skip_blanks(
        self, at: int, room: int, inside: Optional[_Fence]
    ) -> Optional[tuple[int, Optional[_Fence]]]:
        """Step over blanks that would otherwise fill a whole part."""
        source, ruler = self.source, self.ruler
        found = _INK.search(source, at)
        ink = found.start() if found else at
        if inside is None:
            if ink >= ruler.reach(at, room):
                # Keep a little indentation: it stops the line from becoming a
                # heading or a fence once it opens a part.
                keep = max(source.rfind('\n', at, ink) + 1, ink - 4)
                return (keep if keep > at else ink), None
            i = self.fence_at.index(ink + 1)
            if i < 0 or self.fences[i].start != ink:
                return None
            inside = self.fences[i]
            ink = inside.first_ink
        if ink < ruler.reach(at, room - len(inside.closer)):
            return None
        line = source.rfind('\n', at, ink) + 1
        return (line if line > at and line >= inside.body else ink), inside

    # Checks on one candidate

    def _looks_like_syntax(self, resume: int) -> bool:
        """True when a part starting here would gain a heading or a fence."""
        if resume == 0 or self.source[resume - 1] == '\n':
            return False
        return _LINE_SYNTAX.match(self.source, resume) is not None

    def _breaks_span(self, cut: int) -> bool:
        if self.short.index(cut) >= 0:
            return True
        # A long span that an earlier cut has already broken protects nothing.
        return any(spans.start(cut) >= self._at for spans in self.long)

    def _widen(self, cut: int) -> _Cut:
        """Drop the blanks around a prose cut, but keep the next line's indent."""
        source = self.source
        end = cut
        while end > self._at and source[end - 1].isspace():
            end -= 1
        blanks = _SPACES.match(source, end)
        if not blanks:
            return _Cut(end, end)
        newline = source.rfind('\n', end, blanks.end())
        return _Cut(end, newline + 1 if newline >= 0 else blanks.end())

    def _starts_code(self, fence: _Fence, cut: int) -> bool:
        """True when the code before the cut is visible and reads the same."""
        first = self._ink if self._at > fence.start else fence.first_ink
        if first >= cut:
            return False
        if cut < fence.body and self._at <= fence.start and not fence.language:
            word = self.source[fence.content : min(cut, fence.content + 41)].split()[0]
            return not _LANGUAGE.fullmatch(word)
        return True

    # Choosing

    def _choose(self, at: int, room: int, inside: Optional[_Fence]) -> _Cut:
        source, ruler = self.source, self.ruler
        found = _INK.search(source, at)
        self._at = at
        self._ink = found.start() if found else at
        used = self.size - room
        high = ruler.reach(at, room)
        half = (self.size + 1) // 2

        def long_enough(end: int, closer: str) -> bool:
            return used + ruler.units(at, end) + len(closer) >= half

        by_line: Optional[_Cut] = None
        by_word: Optional[_Cut] = None
        low = max(self._ink, ruler.reach(at, half - used - self.size // 4))
        for m in reversed(list(_SPACES.finditer(source, low, high + 1))):
            start, end = m.span()
            i = self.fence_at.index(start)
            if i >= 0:
                fence = self.fences[i]
                closer = fence.closer
                limit = min(end, ruler.reach(at, room - len(closer)))
                newline = source.rfind('\n', start, limit + 1 if limit < end else end)
                if newline >= 0:
                    cut = _Cut(newline, newline + 1, closer, fence)
                    lines = 2 if source.find('\n', start, newline) >= 0 else 1
                else:
                    if limit < start or source.find('\n', start, end) >= 0:
                        continue
                    cut = _Cut(limit, limit, closer, fence)
                    lines = 0
                if (by_line and lines < 2) or (by_word and not lines):
                    continue
                if cut.resume > fence.last_ink or not self._starts_code(fence, cut.end):
                    continue
                if not long_enough(cut.end, closer):
                    continue
            else:
                if end > high:
                    whole = _SPACES.match(source, start)
                    end = whole.end() if whole else end
                newline = source.rfind('\n', start, end)
                lines = 0 if newline < 0 else 1
                if lines and source.find('\n', start, newline) >= 0:
                    lines = 2
                if (by_line and lines < 2) or (by_word and not lines):
                    continue
                cut = _Cut(start, newline + 1 if lines else end)
                if start <= self._ink or not long_enough(start, ''):
                    continue
                if self._breaks_span(start) or self._looks_like_syntax(cut.resume):
                    continue
            if lines == 2:
                return cut
            if lines:
                by_line = cut
            else:
                by_word = cut
        if by_line or by_word:
            return by_line or by_word  # type: ignore[return-value]

        for spans in self.long:
            start = spans.start(high)
            if start > self._ink:
                cut = self._widen(start)
                if long_enough(cut.end, '') and not self._looks_like_syntax(cut.resume):
                    return cut

        i = self.fence_at.index(high)
        if i >= 0:
            fence = self.fences[i]
            shut = source[fence.body_end : fence.end]
            closer = '\n' + shut if shut else fence.closer
            if fence.start < fence.last_ink < ruler.reach(at, room - len(closer)):
                # All the code fits; only blanks before the closing fence do not.
                after = self._widen(fence.end)
                if not self._looks_like_syntax(after.resume):
                    return _Cut(fence.last_ink + 1, after.resume, closer)
            high = max(at + 1, ruler.reach(at, room - len(fence.closer)))
        return self._cut_hard(high)

    def _cut_hard(self, high: int) -> _Cut:
        """Cut near high, stepping back from places that would do damage."""
        source = self.source
        lowest = max(self._at, self._ink) + 1
        fallback: Optional[_Cut] = None
        cut = high
        steps = 0
        while cut >= lowest and steps <= 32:
            start = self.short.start(cut)
            if start >= 0:
                if start < lowest:
                    break
                cut, steps = start, 0
            i = self.fence_at.index(cut)
            if i >= 0:
                fence = self.fences[i]
                if cut > fence.last_ink and fence.last_ink >= lowest:
                    cut = fence.last_ink
                if not self._starts_code(fence, cut):
                    if fence.start < lowest:
                        break
                    cut, steps = fence.start, 0
                    continue
                here = _Cut(cut, cut, fence.closer, fence)
                harmful = False
            else:
                here = self._widen(cut)
                harmful = self._looks_like_syntax(here.resume) or (
                    here.end == cut and source.startswith('``', cut - 1)
                )
            fallback = fallback or here
            if not harmful and not self._glued(cut):
                return here
            cut -= 1
            steps += 1
        if fallback:
            if not fallback.inside and self._looks_like_syntax(fallback.resume):
                # Nowhere better: a kept indent stops the line from turning
                # into a heading or a fence.
                return fallback._replace(resume=max(fallback.end, fallback.resume - 4))
            return fallback
        i = self.fence_at.index(high)
        if i >= 0 and high <= self.fences[i].last_ink:
            return _Cut(high, high, self.fences[i].closer, self.fences[i])
        return _Cut(high, high)

    def _glued(self, cut: int) -> bool:
        """True when the character here belongs to the one before it."""
        if cut >= len(self.source):
            return False
        char = self.source[cut]
        return (
            char == '\u200d'
            or self.source[cut - 1] == '\u200d'
            or '\U0001f3fb' <= char <= '\U0001f3ff'
            or unicodedata.category(char)[0] == 'M'
        )


def split_for_telegram(text: object, size: int = 3500) -> list[str]:
    """Cut markdown source into parts of at most size UTF-16 units each."""
    source = _clean(text)
    if _blank(source):
        return ['']
    size = max(size, 2)
    if _Ruler(source).units(0, len(source)) <= size:
        return [source]
    return _Splitter(source, size).parts()
