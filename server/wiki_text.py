"""Text side of naota_wiki: folding, words, Markdown structure, passages.

Pure functions, no I/O.
"""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import NamedTuple

# A default search (6000 chars, 8 passages) must hold every passage whole.
CHUNK_MAX = 600
# A blank line ends a passage only once it is this full, so an answer stays with its question.
CHUNK_SOFT = CHUNK_MAX * 11 // 20
# Share of words, in order, a question and a page name have in common to count as "reads the name out".
NAME_NEAR = 0.8

_WORD = re.compile(r"[^\W_]+")
_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.*?)[ \t]*$")
_CLOSING_HASHES = re.compile(r"[ \t]+#+$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_CODE_SPAN = re.compile(r"(`+).+?\1")
_SENTENCE_ENDS = (". ", "! ", "? ", "\u2026 ")
_LINK = re.compile(r"!?\[\[([^\[\]]+)\]\]")

# Combining marks used by Latin scripts, plus the Vietnamese d-stroke.
_FOLD_MAP = {code: None for code in range(0x300, 0x370)}
# Grave, acute, tilde, hook above, dot below: the five written Vietnamese tones.
_TONES = "\u0300\u0301\u0303\u0309\u0323"
WORD_CACHE = 2048  # distinct words remembered
_FOLD_MAP[ord("đ")] = "d"
_FOLD_MAP[ord("Đ")] = "d"

_STOP_VI = frozenset(
    "à ạ ấy bị bởi các cái cho chứ có còn cũng của đã đang để đến đều đó được gì hay hoặc "
    "khi là lại mà mình mỗi một này nào nên nếu như nhưng những nhé nữa ở ra rằng rất rồi "
    "sẽ tại thì tôi trong từ và vẫn vào về vì với vậy".split()
)
_STOP_EN = frozenset(
    "a an and are as at be by do does for from how in is it of on or that the this to was "
    "what when where which who why with about can i my we you".split()
)


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def fold(text: str) -> str:
    """Lower case, no accents, d-stroke as d: 'Giá Sỉ' and 'gia si' become equal."""
    if text.isascii():
        return text.casefold()
    return unicodedata.normalize("NFD", text).translate(_FOLD_MAP).casefold()


@lru_cache(maxsize=WORD_CACHE)
def _pair(word: str) -> tuple[str, str]:
    """(folded, spelling). One spelling per accented word: the tone goes last, so 'hoà' and
    'hòa' are equal."""
    if word.isascii():
        return word, word
    marks = unicodedata.normalize("NFD", word)
    return fold(word), "".join(c for c in marks if c not in _TONES) + "".join(c for c in marks if c in _TONES)


_STOP_SPELLED = frozenset(_pair(word)[1] for word in _STOP_VI)
_STOP_PLAIN = frozenset(fold(word) for word in _STOP_VI) | _STOP_EN


def _raw_words(text: str) -> list[str]:
    return _WORD.findall(nfc(text).casefold())


def spelled(text: str) -> list[tuple[str, str]]:
    """Words of a text as (folded, spelling)."""
    return [_pair(word) for word in _raw_words(text)]


# Ways to ask about a thing. Longest first; what is left of the question is the thing itself.
_ASKING = sorted((spelled(phrase) for phrase in (
    "có nghĩa là gì", "nghĩa là gì", "nghĩa là sao", "là cái gì", "là con gì", "là gì", "là ai",
    "như thế nào", "ra sao", "ở đâu", "ở chỗ nào", "hay không")), key=len, reverse=True)
_YES, _NO = spelled("có không")


def _typed_as(word: tuple, known: tuple) -> bool:
    return word[0] == known[0] and word[1] in known


def topic(query: str) -> list[tuple[str, str]]:
    """Words of a question without its way of asking: 'X la gi', 'co X khong' leave X.

    Whole phrases only, since each word alone may be the topic: 'la' is also 'lá'.
    """
    pairs = spelled(query)
    keep = [True] * len(pairs)
    at = 0
    while at < len(pairs):
        size = next((len(phrase) for phrase in _ASKING if len(pairs) - at >= len(phrase)
                     and all(map(_typed_as, pairs[at:], phrase))), 0)
        keep[at:at + size] = [False] * size
        at += size or 1
    if pairs and _typed_as(pairs[-1], _NO):
        yes = [at for at, word in enumerate(pairs) if keep[at] and _typed_as(word, _YES)]
        for at in yes[-1:] + [len(pairs) - 1]:
            keep[at] = False
    return [word for word, kept in zip(pairs, keep) if kept] or pairs


def _field(text: str) -> list[tuple[str, str]]:
    """Like spelled(), but text written without any accent gets spelling '': it fits every accent."""
    pairs = spelled(text)
    return pairs if any(term != form for term, form in pairs) else [(term, "") for term, _ in pairs]


def terms_of(text: str) -> set:
    """Distinct words of a text, as _field() spells them; each distinct word is looked at once."""
    pairs = set(map(_pair, set(_raw_words(text))))
    return pairs if any(term != form for term, form in pairs) else {(term, "") for term, _ in pairs}


def words(text: str) -> list[str]:
    return _WORD.findall(fold(text))


def squash(text: str) -> str:
    """Folded words joined by single spaces, for comparing names."""
    return " ".join(words(text))


class Ask(NamedTuple):
    """One word of a question and which spellings in the notes it may stand for."""
    term: str
    form: str
    exact: bool  # typed with accents: another accent is another word
    shy: bool  # typed without accents and looks like a filler: 'da' may be 'đá', never 'đã'
    lean: bool = False  # shy beside plainer words: only a real accent in the notes proves it

    def fits(self, form: str) -> bool:
        if self.shy and (form in _STOP_SPELLED or (not form and self.term in _STOP_EN)):
            return False
        if self.lean and form in ("", self.term):
            return False
        return not self.exact or not form or form == self.form

    def may_fit(self, form: str) -> bool:
        """Written without accents, so it proves nothing alone, only next to another asked word."""
        return (self.lean and form in ("", self.term) and form not in _STOP_SPELLED
                and self.term not in _STOP_EN)


def asks(query: str) -> list[Ask]:
    """Distinct words of what is asked about, without fillers. Only fillers: they are kept."""
    pairs = list(dict.fromkeys(topic(query)))
    accented = any(term != form for term, form in pairs)  # not of the asking words: "da là gì"
    if not accented:
        firm = any(term not in _STOP_PLAIN for term, _ in pairs)
        return [Ask(term, form, False, shy, shy and firm)
                for term, form in pairs for shy in (term in _STOP_PLAIN,)]
    every = [Ask(term, form, True, False) for term, form in pairs]
    return [ask for ask in every if ask.form not in _STOP_SPELLED and ask.form not in _STOP_EN] or every


def chunk_words(title: str, head: str, body: str) -> list[list[tuple[str, str]]]:
    """Words of a passage; page title and heading path count as its text."""
    return [_field(title), _field(head), _field(body)]


def chunk_terms(title: str, head: str, body: str) -> set:
    return terms_of(title) | terms_of(head) | terms_of(body)


def name_nearness(asked: list, name: list) -> float:
    """0 to 1: how much of a question and of a page name is the same words in the same order."""
    total = len(asked) + len(name)
    have = {term for term, _ in asked}
    if 2 * sum(term in have for term, _ in name) / total < NAME_NEAR:
        return 0.0  # cheap upper bound: thousands of names are compared per search
    row = [0] * (len(name) + 1)
    for term, form in asked:
        before = 0
        for at, (other, spelling) in enumerate(name, 1):
            same = term == other and (form == spelling or term in (form, spelling))
            before, row[at] = row[at], before + 1 if same else max(row[at], row[at - 1])
    return 2 * row[-1] / total


def link_key(name: str) -> str:
    """Canonical form of a page name or path as used in [[links]] and lookups."""
    key = nfc(str(name)).replace("\\", "/").strip()
    while key.startswith("./"):
        key = key[2:]
    key = key.strip("/").strip()
    if key.casefold().endswith(".md"):
        key = key[:-3]
    return key.casefold()


def title_of(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return name[:-3] if name.casefold().endswith(".md") else name


def split_lines(text: str) -> list[str]:
    """Lines as a line-offset reader counts them: split on LF only."""
    lines = [line.rstrip("\r") for line in text.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()
    return lines


class Heading(NamedTuple):
    line: int  # 1-based file line
    level: int
    title: str
    raw: str


class Chunk(NamedTuple):
    first: int
    last: int
    head: str  # heading path, "" before the first heading
    body: str


class Note(NamedTuple):
    lines: list[str]
    body_start: int  # index of the first line after the front matter
    headings: list[Heading]
    links: dict[str, list]  # key -> [target as written, times seen]
    chunks: list[Chunk]


def _front_matter_end(lines: list[str]) -> int:
    if not lines or lines[0].strip() != "---":
        return 0
    for index in range(1, len(lines)):
        if lines[index].strip() in ("---", "..."):
            return index + 1
    return 0  # never closed: it is ordinary text


def _collect_links(line: str, links: dict[str, list]) -> None:
    if "[[" not in line:
        return
    for match in _LINK.finditer(_CODE_SPAN.sub(" ", line)):
        target = match.group(1).split("|", 1)[0].split("#", 1)[0].rstrip("\\").strip()
        key = link_key(target)
        if not key:
            continue  # [[#Section]] points inside the same page
        entry = links.setdefault(key, [target, 0])
        entry[1] += 1


def split_long(line: str, width: int) -> list[str]:
    """Cut one over-long line into pieces of at most width: after a sentence, else at a space."""
    pieces: list[str] = []
    pos = 0
    while len(line) - pos > width:
        cut = 1 + max(line.rfind(end, pos, pos + width + 1) for end in _SENTENCE_ENDS)
        if cut <= pos:
            cut = line.rfind(" ", pos + 1, pos + width + 1)
        if cut <= pos:
            cut = pos + width
        pieces.append(line[pos:cut])
        pos = cut
    pieces.append(line[pos:])
    return [piece for piece in (p.strip() for p in pieces) if piece]


def _make_chunks(lines: list[str], start: int, headings: list[Heading]) -> list[Chunk]:
    marks = {heading.line: heading for heading in headings}
    chunks: list[Chunk] = []
    stack: list[Heading] = []
    head = ""
    buffer: list[tuple[int, str]] = []
    size = 0

    def flush() -> None:
        nonlocal buffer, size
        while buffer and not buffer[-1][1].strip():
            buffer.pop()
        while buffer and not buffer[0][1].strip():
            buffer.pop(0)
        if buffer:
            body = "\n".join(text for _, text in buffer)
            chunks.append(Chunk(buffer[0][0], buffer[-1][0], head, body))
        buffer, size = [], 0

    for number in range(start + 1, len(lines) + 1):
        line = lines[number - 1]
        heading = marks.get(number)
        if heading:
            flush()  # a passage never crosses a heading
            while stack and stack[-1].level >= heading.level:
                stack.pop()
            stack.append(heading)
            head = " > ".join(item.title for item in stack)
        if len(line) > CHUNK_MAX:
            flush()
            chunks.extend(Chunk(number, number, head, piece) for piece in split_long(line, CHUNK_MAX))
            continue
        if size + len(line) + 1 > CHUNK_MAX + 1:
            flush()
        elif size >= CHUNK_SOFT and not line.strip():
            flush()
            continue
        buffer.append((number, line))
        size += len(line) + 1
    flush()
    return chunks


def parse(text: str) -> Note:
    lines = split_lines(text)
    start = _front_matter_end(lines)
    headings: list[Heading] = []
    links: dict[str, list] = {}
    for index in range(start):
        _collect_links(lines[index], links)  # Obsidian counts links in properties
    fence = ""
    for index in range(start, len(lines)):
        line = lines[index]
        mark = _FENCE.match(line)
        if fence:
            closes = mark and mark.group(1)[0] == fence[0] and len(mark.group(1)) >= len(fence)
            if closes and not mark.group(2).strip():
                fence = ""
            continue
        if mark:
            fence = mark.group(1)
            continue
        found = _HEADING.match(line)
        if found:
            title = _CLOSING_HASHES.sub("", found.group(2)).strip()
            if title:
                headings.append(Heading(index + 1, len(found.group(1)), title, line.strip()))
        _collect_links(line, links)
    return Note(lines, start, headings, links, _make_chunks(lines, start, headings))


def section_end(note: Note, heading: Heading) -> int:
    """Last file line of a section: it runs to the next heading of the same or a higher level."""
    end = len(note.lines)
    for other in note.headings:
        if other.line > heading.line and other.level <= heading.level:
            end = other.line - 1
            break
    while end > heading.line and not note.lines[end - 1].strip():
        end -= 1
    return end


def clip_lines(lines: list[str], budget: int) -> tuple[str, int, bool]:
    """Whole lines that fit the budget: (text, lines taken, cut inside a line).

    Only when the very first line is longer than the budget is it cut inside.
    """
    used = 0
    taken = 0
    for line in lines:
        cost = len(line) + (1 if taken else 0)
        if used + cost > budget:
            break
        used += cost
        taken += 1
    if taken == 0 and lines and budget > 0:
        piece = lines[0][:budget]
        space = piece.rfind(" ")
        return (piece[:space] if space > 0 else piece), 0, True
    return "\n".join(lines[:taken]), taken, False
