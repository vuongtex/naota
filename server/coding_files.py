"""Reading, editing and searching source files on behalf of a language model.

A model works from what it remembers of a file, and memory is sometimes wrong. The functions here
are built so that such a mistake ends in a message, not in a damaged file. A caller can rely on:

- `doc_theo_dong`: a page reaches the model whole. It is smaller than the 60,000 characters the
  tool loop keeps of one result (unless a single line is longer than that), ends between two lines,
  and says how to go on.
- `sua_file` / `thay_the`: text is replaced only where the file says the same thing, give or take
  spacing and typographic characters. Any other difference, or several candidates, changes nothing
  and the answer shows the lines that are really there.
- `chan_ghi_de`: in a Coding session, a file is not replaced as a whole before that session has seen
  all of its present content.
- `kiem_loi_moi`: a syntax error is mentioned only when the edit just made caused it.
- `tim`: works with and without ripgrep installed, and leaves dependency folders out either way.

Whether a path may be touched at all is settled before a call gets here (`mcp_hub._safe_path`).
Lines of a file that holds keys are never shown: the caller passes the test for that (`giau`).
The module knows neither the hub nor permissions and needs only the standard library, so its tests
run on a bare temporary folder.
"""

from __future__ import annotations

import ast, contextlib, difflib, fnmatch, hashlib, json, os  # noqa: E401
import re, shutil, subprocess, tempfile, threading, time, unicodedata  # noqa: E401
from bisect import bisect_left, bisect_right
from collections import Counter
from functools import cached_property
from itertools import accumulate, chain
from pathlib import Path
from typing import Callable, Dict, List, NamedTuple, Optional, Tuple

import winproc  # child processes run without a console window on Windows

Span = Tuple[int, int]

# ----- paged reading -----
# The tool loop trims a result of a Coding session to `engine.CAT_KET_QUA_CODING` (60,000
# characters) by dropping its middle, so a page stays well under that: 50,000 characters.
# That is the limit that ends a page of ordinary code, after some 1,000 to 1,500 lines. The line
# limit is for files of very short lines (lists, data): 2000 lines share 50,000 characters at 25
# each, number and line break included, and shorter lines than that are not worth a longer page.
DOC_DONG_MAC_DINH = 2000
DOC_KY_TU_TOI_DA = 50_000

_NUMBERED_LINE = re.compile(r'^\s*\d+\|')


def _bounded_int(value, fallback: int, low: int, high: Optional[int] = None) -> int:
    """`value` as an int kept inside [low, high]; `fallback` when it is empty or not a number."""
    try:
        number = int(value or fallback)
    except (TypeError, ValueError):
        return fallback
    if high is not None:
        number = min(number, high)
    return max(low, number)


def doc_theo_dong(
    text: str, offset: int = 1, limit: int = DOC_DONG_MAC_DINH
) -> Tuple[str, int, int]:
    """(numbered text "N|line", last line read, total lines).

    When the character cap is reached the page ends on a LINE BOUNDARY, never inside a line: a
    half line is a line the model would copy wrongly into old_string on its next edit."""
    rows = text.split('\n')
    if text.endswith('\n'):
        rows.pop()  # the empty piece after the final newline is not a line
    total = len(rows)
    first = _bounded_int(offset, 1, 1)
    count = _bounded_int(limit, DOC_DONG_MAC_DINH, 1, DOC_DONG_MAC_DINH)
    if total == 0:
        return '(file rỗng)', 0, 0
    if first > total:
        return f'(file chỉ có {total} dòng, offset {first} đã quá cuối file)', total, total
    stop = min(total, first - 1 + count)
    width = len(str(min(total, first + count - 1)))
    page: List[str] = []
    size = 0
    last = first - 1
    for number in range(first, stop + 1):
        numbered = str(number).rjust(width) + '|' + rows[number - 1]
        cost = len(numbered) + 1
        if page and size + cost > DOC_KY_TU_TOI_DA:
            break
        page.append(numbered)
        size += cost
        last = number
    body = '\n'.join(page)
    if last < total:
        body += (
            f'\n… [đã đọc dòng {first}-{last} trên tổng {total}. '
            f'Đọc tiếp: gọi lại với offset={last + 1}]'
        )
    return body, last, total


# ----- who read what, so unread files are not overwritten -----
# Keyed by (session, absolute path). Only Coding sessions consult it; the brain still writes its
# notes freely, since memories, reports and drafts never needed a read first.
_READS: Dict[Tuple[str, str], dict] = {}
_READS_LOCK = threading.Lock()
# Room for 50 sessions that each read 200 files, more than one server sees between restarts. An
# entry takes a few hundred bytes, so this is a few MB at most; dropping one only costs a new read.
_READS_CAP = 50 * 200


def _modified_ns(path: Path) -> int:
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def _read_key(sid: str, path) -> Tuple[str, str]:
    return str(sid), str(Path(path).resolve())


def ghi_nhan_doc(sid: str, p: Path, den_dong: int, tong: int, offset: int = 1) -> None:
    """Record how far session `sid` has read `p`. Reading on from line 1 to the end without a gap
    counts as a full read."""
    if sid:
        key = _read_key(sid, p)
        with _READS_LOCK:
            _note_read(key, _modified_ns(Path(p)), den_dong, tong, offset)
            while len(_READS) > _READS_CAP:
                del _READS[next(iter(_READS))]


def _note_read(key: Tuple[str, str], stamp: int, last_line, total, offset: int) -> None:
    """Fold one read into the entry of `key`. The caller holds `_READS_LOCK`."""
    entry = _READS.get(key) or {}
    if entry.get('mtime') != stamp:
        entry = {'mtime': stamp, 'toi': 0}  # the file changed: earlier reads no longer count
    reached = int(entry.get('toi') or 0)
    # Contiguous: this read starts no later than one line past what was already covered.
    if offset <= reached + 1:
        entry['toi'] = max(reached, int(last_line))
    entry['tong'] = int(total)
    _READS[key] = entry


def ghi_nhan_ghi(sid: str, p: Path) -> None:
    """Just written or edited: the model knows the current content, so treat it as fully read."""
    if sid:
        key = _read_key(sid, p)
        with _READS_LOCK:
            _READS[key] = {'mtime': _modified_ns(Path(p)), 'toi': 10**9, 'tong': 0}


def chan_ghi_de(sid: str, p: Path) -> str:
    """Why overwriting `p` is refused, or '' when allowed. Call it BEFORE touching the disk."""
    target = Path(p)
    if not sid or not target.exists():
        return ''
    with _READS_LOCK:
        entry = dict(_READS.get((str(sid), str(target.resolve()))) or {})
    name = target.name
    if not entry:
        return (
            f"ERROR: '{name}' đang có nội dung mà phiên này chưa xem lần nào, nên chưa ghi gì. "
            'Chỉ đổi vài đoạn: dùng naota_edit_file. '
            'Muốn thay cả file: gọi naota_read_file xem hết nội dung cũ, rồi ghi lại.'
        )
    if entry.get('mtime') != _modified_ns(target):
        return (
            f"ERROR: '{name}' trên đĩa đã đổi so với bản phiên này xem, do người dùng hoặc một "
            'lệnh khác. Ghi bây giờ sẽ xoá thay đổi đó, nên chưa ghi gì. '
            'Gọi naota_read_file xem bản mới, hoặc dùng naota_edit_file sửa riêng đoạn cần đổi.'
        )
    seen, total = int(entry.get('toi') or 0), int(entry.get('tong') or 0)
    if seen < total:
        return (
            f"ERROR: '{name}' có {total} dòng mà phiên này mới đọc tới dòng {seen}. "
            f'Ghi cả file sẽ làm mất {total - seen} dòng chưa xem, nên chưa ghi gì. '
            f'Đọc tiếp bằng naota_read_file với offset={seen + 1}, '
            'hoặc dùng naota_edit_file nếu chỉ sửa một đoạn.'
        )
    return ''


def giong_output_doc(content: str) -> bool:
    """Is this text naota_read_file output ("N|...") pasted back?"""
    sample = [line for line in str(content or '').split('\n') if line.strip()][:8]
    numbered = sum(1 for line in sample if _NUMBERED_LINE.match(line))
    return len(sample) >= 3 and numbered >= max(3, len(sample) - 1)


# ----- where a passage is in the file -----
# A refused edit costs one retry, a wrong one costs the user's file. So a passage is found verbatim,
# or as the same text apart from layout (blanks) and typography (curly quotes and the like). Lines
# are cut into code and string literals first, because inside a literal every blank is content.

_BLANKS = ' \t\u00a0\u2002\u2003\u2009\u202f\u3000'
_BLANK_RUN = re.compile(f'[{_BLANKS}]+')
# Typographic characters a model swaps with plain ones, and what each may stand for. Longest first.
_PLAIN = {
    **dict.fromkeys('\u201c\u201d\u201e', ('"',)),
    **dict.fromkeys('\u2018\u2019', ("'",)),
    **dict.fromkeys('\u2010\u2011\u2013\u2212', ('-',)),
    '\u2014': ('--', '-'),
    '\u2026': ('...',),
    **dict.fromkeys(_BLANKS[2:], (' ',)),
}
_PLAIN_BLANKS = str.maketrans(dict.fromkeys(_BLANKS[2:], ' '))
# The loose form drops blanks and dashes and folds the rest. Two lines that match always have the
# same loose form, which makes it a cheap filter; it never decides a match on its own.
_LOOSE = str.maketrans(
    {
        **{special: plain[0] for special, plain in _PLAIN.items()},
        **dict.fromkeys(_BLANKS + '-\u2010\u2011\u2013\u2212\u2014', None),
    }
)

_TRIPLES = ('"""', "'''")
# Three curly quotes in a row are a triple quote that was typed nicely.
_CURLY_TRIPLES = ('\u201c{3}|\u201d{3}|\u201e{3}', '\u2018{3}|\u2019{3}')
_TRIPLE = re.compile('|'.join((*_TRIPLES, *_CURLY_TRIPLES)))
_OPENING = re.compile(rf'\\.|`{{3,}}|{_TRIPLE.pattern}|["\'`\u201c\u201d\u201e\u2018\u2019]')
_CLOSING = {
    **{mark: re.compile(rf'\\.|{mark}|{curly}') for mark, curly in zip(_TRIPLES, _CURLY_TRIPLES)},
    **{mark: re.compile(r'\\.|' + mark) for mark in ('"', "'", '`')},
    **dict.fromkeys('\u201c\u201d\u201e', re.compile(r'\\.|[\u201c\u201d\u201e]')),
    **dict.fromkeys('\u2018\u2019', re.compile(r'\\.|[\u2018\u2019]')),
}
# f'a b' is a literal although its quote sits between two letters, unlike the one in don't.
_LITERAL_PREFIX = re.compile(r'(?<!\w)(?:(?i:[bfrtu]|[bft]r|r[bft])|[ELNX])$')


class _Refused(Exception):
    """The edit is not safe; the message goes back to the model."""


def _is_apostrophe(text: str, at: int) -> bool:
    between = text[max(0, at - 1) : at].isalpha() and text[at + 1 : at + 2].isalpha()
    return between and not _LITERAL_PREFIX.search(text[max(0, at - 3) : at])


def _next_opening(text: str, start: int) -> Tuple[int, str]:
    """Where the next string literal opens and with what, or (-1, '')."""
    for hit in _OPENING.finditer(text, start):
        mark, at = hit.group(), hit.start()
        if mark[0] == '\\' or mark.startswith('```'):
            continue
        if mark in ("'", '\u2018', '\u2019') and _is_apostrophe(text, at):
            continue
        if len(mark) == 3:
            mark = _TRIPLES[mark[0] in "'\u2018\u2019"]
        return at, mark
    return -1, ''


def _literals(text: str, opener: str = '') -> Tuple[List[Tuple[int, int, str]], str]:
    """The (start, end, opener) of each literal, and the opener still open at the end of `text`.

    `opener` is the literal `text` starts in, if any. A quote that never closes makes everything
    after it literal: refusing there is cheaper than guessing."""
    spans = []
    start = body = 0
    while True:
        if not opener:
            start, opener = _next_opening(text, body)
            if not opener:
                return spans, ''
            body = start + len(opener)
        marks = _CLOSING[opener].finditer(text, body)
        closing = next((hit for hit in marks if hit.group()[0] != '\\'), None)
        spans.append((start, closing.end() if closing else len(text), opener))
        if not closing:
            return spans, opener
        body, opener = closing.end(), ''


def _pieces(text: str, opener: str) -> List[str]:
    """`text` cut into code, literal, code, literal...: blanks squeezed in code, kept in literals.

    A closed literal is always followed by a code piece, so moving a border changes the pieces."""
    spans, still_open = _literals(text, opener)
    pieces, done = [], 0
    for start, end, _ in spans:
        pieces += [_BLANK_RUN.sub(' ', text[done:start]), text[start:end]]
        done = end
    if not still_open:
        pieces.append(_BLANK_RUN.sub(' ', text[done:]).rstrip(' '))
    pieces[0] = pieces[0].lstrip(' ')
    return pieces


def _stand_ins(old: str, real: str) -> Optional[List[Tuple[str, str]]]:
    """Walk two pieces side by side; see `_pair_up`."""
    pairs = []
    i = j = 0
    while i < len(old) and j < len(real):
        mine, there = old[i], real[j]
        if mine != there:
            as_mine = next((p for p in _PLAIN.get(mine, ()) if real.startswith(p, j)), '')
            as_there = next((p for p in _PLAIN.get(there, ()) if old.startswith(p, i)), '')
            if as_mine:
                there = as_mine
            elif as_there:
                mine = as_there
            else:
                return None
        if mine in _PLAIN:
            pairs.append((mine, there))
        i += len(mine)
        j += len(there)
    return pairs if i == len(old) and j == len(real) else None


def _pair_up(old: str, real: str, opener: str = '') -> Optional[List[Tuple[str, str]]]:
    """None when the texts differ in more than layout and typography. Otherwise what each
    typographic character of `old` stands for in `real` (itself, or a plain form)."""
    old_pieces, real_pieces = _pieces(old, opener), _pieces(real, opener)
    if len(old_pieces) != len(real_pieces):
        return None
    pairs: List[Tuple[str, str]] = []
    for ours, theirs in zip(old_pieces, real_pieces):
        found = _stand_ins(ours, theirs)
        if found is None:
            return None
        pairs += found
    return pairs


def _split_rows(text: str) -> List[str]:
    rows = text.split('\n')
    if len(rows) > 1 and not rows[-1]:
        rows.pop()  # the empty piece after a final newline is not a line
    return rows


def _row_openers(rows: List[str], opener: str) -> List[str]:
    """The triple quote each row starts inside of, when the first one starts inside `opener`."""
    openers = []
    for row in rows:
        openers.append(opener)
        if opener or _TRIPLE.search(row):
            still_open = _literals(row, opener)[1]
            opener = still_open if still_open in _TRIPLES else ''
    return openers


class _Page:
    """The file as matching sees it: LF only, with the way back to the real offsets."""

    def __init__(self, raw: str):
        self.raw = raw
        self.flat = raw.replace('\r\n', '\n')
        self._crlf = [hit.start() - n for n, hit in enumerate(re.finditer('\r\n', raw))]
        self._cuts: Dict[int, list] = {}

    @cached_property
    def rows(self) -> List[str]:
        return _split_rows(self.flat)

    @cached_property
    def starts(self) -> List[int]:
        return [0, *accumulate(len(row) + 1 for row in self.rows)][:-1]

    @cached_property
    def loose_rows(self) -> List[str]:
        return self.flat.translate(_LOOSE).split('\n')[: len(self.rows)]

    @cached_property
    def openers(self) -> List[str]:
        """The triple quote each row starts inside of. One that is never closed opens nothing."""
        last = {mark: self.flat.rfind(mark) for mark in _TRIPLES}
        if max(last.values()) < 0:
            return [''] * len(self.rows)
        openers, opener = [], ''
        for number, row in enumerate(self.rows):
            openers.append(opener)
            if any(mark in row for mark in ([opener] if opener else _TRIPLES)):
                still_open = _literals(row, opener)[1]
                opener = still_open if last.get(still_open, -1) >= self.row_end(number) else ''
        return openers

    def row_at(self, offset: int) -> int:
        return bisect_right(self.starts, offset) - 1

    def row_end(self, number: int) -> int:
        return self.starts[number] + len(self.rows[number])

    def raw_at(self, offset: int) -> int:
        return offset + bisect_left(self._crlf, offset)

    def opener_at(self, offset: int) -> str:
        """The literal that is open at `offset`, or ''."""
        number = self.row_at(offset)
        column = offset - self.starts[number]
        if column == 0:
            return self.openers[number]
        if number not in self._cuts:
            self._cuts[number] = _literals(self.rows[number], self.openers[number])[0]
        cuts = self._cuts[number]
        before = bisect_left(cuts, (column,)) - 1
        return cuts[before][2] if before >= 0 and column < cuts[before][1] else ''

    def line_break(self, offset: int) -> str:
        """The line end to write at `offset`: that of its row, or of the row before the last."""
        number = self.row_at(offset)
        end = self.row_end(number)
        if end >= len(self.flat):
            end = self.starts[number] - 1
        at = bisect_left(self._crlf, end)
        return '\r\n' if at < len(self._crlf) and self._crlf[at] == end else '\n'


class _Found(NamedTuple):
    """Where `old` (as finally read) is. `clashes`: same text, but nested in another way."""

    old: str
    spans: List[Span]
    exact: bool
    clashes: List[int]
    kind: str = ''  # set when old was not taken as typed
    first_number: int = 0


def _occurrences(text: str, part: str) -> List[Span]:
    """Every occurrence, overlapping ones included."""
    spans = []
    at = text.find(part)
    while at >= 0:
        spans.append((at, at + len(part)))
        at = text.find(part, at + 1)
    return spans


def _matching_rows(page: _Page, rows: List[str]) -> List[int]:
    """First row of each place where all `rows` match whole lines, indentation not yet compared.

    One pass over the file: bit i of `alive` says that rows 0..i match the lines ending here. That
    stays linear when the same line is repeated thousands of times."""
    wanted: Dict[str, List[int]] = {}
    for index, row in enumerate(rows):
        wanted.setdefault(row.translate(_LOOSE), []).append(index)
    top = 1 << (len(rows) - 1)
    found = []
    for first_opener in sorted(set(page.openers)):
        openers = _row_openers(rows, first_opener)
        masks: Dict[Tuple[str, str], int] = {}
        alive = 0
        for number, loose in enumerate(page.loose_rows):
            group = wanted.get(loose)
            if group is None:
                alive = 0
                continue
            real = (page.rows[number], page.openers[number])
            if real not in masks:
                same = {row: _pair_up(row, *real) is not None for row in {rows[n] for n in group}}
                masks[real] = sum(1 << n for n in group if openers[n] == real[1] and same[rows[n]])
            alive = (alive << 1 | 1) & masks[real]
            if alive & top:
                found.append(number - len(rows) + 1)
    return sorted(found)


_ROW_TOKEN = re.compile(f'[{_BLANKS}]+|--|\\.\\.\\.|.', re.S)
_LONGEST_PART = 20_000  # a longer one-line passage is only looked for as a whole line


def _token_source(token: str) -> str:
    """A regex for one token of old text and everything it may face in the file."""
    if token[0] in _BLANKS:
        return f'[{_BLANKS}]+'
    faces = [token, *_PLAIN.get(token, ())]
    faces += [special for special, plain in _PLAIN.items() if token in plain]
    return f"(?:{'|'.join(map(re.escape, faces))})"


def _parts_of_rows(page: _Page, old: str) -> List[Span]:
    """Places where a one-line `old` is a delimited part of a line. The regex proposes, the
    literal-aware comparison decides."""
    if '\n' in old or len(old) > _LONGEST_PART:
        return []
    source = ''.join(map(_token_source, _ROW_TOKEN.findall(old.strip(_BLANKS))))
    left = f'^[{_BLANKS}]*' if old[0] in _BLANKS else f'(?<![^{_BLANKS}\\n(\\[{{,;])'
    right = f'(?=[{_BLANKS}\\n)\\]}},;(]|\\Z|:(?:[{_BLANKS}\\n]|\\Z))'
    if old[-1] in _BLANKS:
        right = f'(?:[{_BLANKS}]+|$)'
    spans = []
    for hit in re.finditer(f'{left}(?=({source}{right}))', page.flat, re.M):
        start, end = hit.start(), hit.end(1)
        if _pair_up(old, page.flat[start:end], page.opener_at(start)) is not None:
            spans.append((start, end))
    return spans


def _find(page: _Page, old: str) -> _Found:
    """Every place of `old`; verbatim ones, when there are any, hide the others."""
    spans = _occurrences(page.flat, old)
    if spans:
        return _Found(old, spans, True, [])
    rows = _split_rows(old)
    clashes = []
    whole = set()
    for first in _matching_rows(page, rows):
        if _indent_clash(rows, page.rows[first : first + len(rows)]):
            clashes.append(first)
        else:
            spans.append((page.starts[first], page.row_end(first + len(rows) - 1)))
            whole.add(first)
    taken = whole.union(clashes)
    spans += [part for part in _parts_of_rows(page, old) if page.row_at(part[0]) not in taken]
    return _Found(old, sorted(spans), False, clashes)


# ----- indentation -----


def _indent(row: str) -> str:
    return row[: len(row) - len(row.lstrip(_BLANKS))].translate(_PLAIN_BLANKS)


def _indent_pairs(old_rows: List[str], real_rows: List[str]) -> List[Tuple[str, str, int]]:
    """(indentation in old, in the file, line of old) for the lines that hold text."""
    return [
        (_indent(old), _indent(real), number)
        for number, (old, real) in enumerate(zip(old_rows, real_rows), 1)
        if old.strip(_BLANKS)
    ]


def _indent_clash(old_rows: List[str], real_rows: List[str]) -> str:
    """Why the two indentations do not describe the same nesting, or ''."""
    pairs = _indent_pairs(old_rows, real_rows)
    if all(ours == theirs for ours, theirs, _ in pairs):
        return ''
    for side in (0, 1):
        if len(set(''.join(pair[side] for pair in pairs))) > 1:
            return 'thụt lề trộn tab với dấu cách'
    levels = sorted((len(ours), len(theirs), number) for ours, theirs, number in pairs)
    for (ours, theirs, one), (next_ours, next_theirs, other) in zip(levels, levels[1:]):
        if (ours == next_ours) != (theirs == next_theirs) or next_theirs < theirs:
            first, second = sorted((one, other))
            return (
                f'thụt lề dòng {first} so với dòng {second} của old_string '
                'không giống quan hệ của hai dòng đó trong file'
            )
    return ''


def _file_level(level: int, levels: Dict[int, int]) -> Optional[int]:
    """The width the file gives to a `level` of old text; None when several answers are possible."""
    if level in levels:
        return levels[level]
    (first, base), *others = sorted(levels.items())
    if not others:
        if first == 0:
            return base + level
        return level if first == base else None
    run, rise = others[0][0] - first, others[0][1] - base
    if any((theirs - base) * run != (ours - first) * rise for ours, theirs in others):
        return None
    steps, rest = divmod((level - first) * rise, run)
    return base + steps if not rest and base + steps >= 0 else None


def _reindent(new: str, old_rows: List[str], real_rows: List[str]) -> str:
    """`new` moved from the indentation of old text to that of the file."""
    pairs = _indent_pairs(old_rows, real_rows)
    if all(ours == theirs for ours, theirs, _ in pairs):
        return new
    levels = {len(ours): len(theirs) for ours, theirs, _ in pairs}
    file_blank = ''.join(theirs for _, theirs, _ in pairs)[:1]
    typed_blank = ''.join(ours for ours, _, _ in pairs)[:1] or file_blank
    rows = new.split('\n')
    for index, row in enumerate(rows):
        if not row.strip(_BLANKS):
            continue
        typed = _indent(row)
        level = _file_level(len(typed), levels) if not typed.strip(typed_blank) else None
        if level is None:
            raise _Refused(
                f'Thụt lề của old_string khác file, và dòng {index + 1} của new_string '
                f"('{row.strip()[:80]}') thụt một mức không suy chắc được ra mức nào trong file. "
                'Chưa sửa gì. Đọc lại bằng naota_read_file rồi gửi cả hai đoạn với đúng thụt lề '
                f'của file. Dòng đầu của đoạn đó trong file là:\n{real_rows[0][:200]}'
            )
        rows[index] = file_blank * level + row[len(typed) :]
    return '\n'.join(rows)


# ----- old text that was not typed as it is in the file -----

_ESCAPE = re.compile(r'\\(r\\n|[nt"\'])|\\')
_PASTED_NUMBER = re.compile(r' *([0-9]{1,9})\|')


def _unescape(text: str) -> Optional[str]:
    """Text that arrived escaped twice, read back; None when another reading is possible."""
    codes = [hit[1] for hit in _ESCAPE.finditer(text)]
    if None in codes or any(codes.count(mark) not in (0, text.count(mark)) for mark in '"\''):
        return None
    meaning = {'n': '\n', 'r\\n': '\n', 't': '\t'}
    decoded = _ESCAPE.sub(lambda hit: meaning.get(hit[1], hit[1]), text)
    for start, end, _ in _literals(decoded)[0]:
        inside = decoded[start:end]
        if '\n' in inside or ('t' in codes and '\t' in inside):
            return None
    return decoded


def _escaped_breaks(text: str) -> bool:
    return '\\n' in text and '\n' not in text


def _drop_numbers(text: str) -> Tuple[int, str]:
    """(number of the first line, text without the "N|" prefixes). 0: no line has a prefix.
    -1: only some lines have one, or the numbers do not rise by one."""
    rows = text.split('\n')
    hits = [_PASTED_NUMBER.match(row) for row in rows]
    if not any(hits):
        return 0, text
    if any(row.strip(_BLANKS) and not hit for row, hit in zip(rows, hits)):
        return -1, text
    firsts = {int(hit[1]) - index for index, hit in enumerate(hits) if hit}
    if len(firsts) > 1 or min(firsts) < 1:
        return -1, text
    return firsts.pop(), '\n'.join(row[hit.end() :] if hit else row for row, hit in zip(rows, hits))


def _locate(page: _Page, old: str, replace_all: bool) -> _Found:
    """`old` as typed, else with escaped line breaks read as real, else without line numbers."""
    typed = _find(page, old)
    if typed.spans:
        return typed
    decoded = _unescape(old) if _escaped_breaks(old) else None
    if decoded and decoded.strip():
        found = _find(page, decoded)
        if found.spans:
            return found._replace(kind='escaped_breaks')
    first, bare = _drop_numbers(old)
    if first < 1 or not bare.strip():
        return typed
    found = _find(page, bare)
    if not found.spans:
        return typed
    numbered = [span for span in found.spans if page.row_at(span[0]) == first - 1]
    if not numbered:
        raise _Refused(
            f'old_string mang số dòng {first} nhưng đoạn đó không nằm ở dòng {first}. '
            f'Trong file nó ở:\n{_listed_places(page, found.spans)}\n'
            'Đọc lại bằng naota_read_file rồi gửi đúng đoạn cần sửa.'
        )
    if not replace_all:
        found = found._replace(spans=numbered)
    return found._replace(kind='line_numbers', first_number=first)


def _read_new(found: _Found, new: str) -> str:
    """New text read the way old text had to be read."""
    if found.kind == 'escaped_breaks' and '\\' in new:
        decoded = None if '\n' in new else _unescape(new)
        if decoded is None:
            raise _Refused(
                'old_string có \\n ở dạng hai ký tự thay vì xuống dòng thật, còn new_string thì '
                'không chắc \\ nào là xuống dòng, \\ nào là chữ trong code. Chưa sửa gì. '
                'Gửi lại cả hai đoạn với xuống dòng thật.'
            )
        return decoded
    if found.kind == 'line_numbers':
        first, bare = _drop_numbers(new)
        if first not in (0, found.first_number):
            raise _Refused(_numbers_astray(new, found.first_number))
        return bare
    return new


def _numbers_astray(new: str, first: int) -> str:
    for number, row in enumerate(new.split('\n'), first):
        hit = _PASTED_NUMBER.match(row)
        if row.strip(_BLANKS) and (not hit or int(hit[1]) != number):
            break
    return (
        f'old_string có kèm số dòng, còn new_string thì lệch: chỗ đáng lẽ là "{number}|" lại là '
        f"'{row.strip()[:80]}'. Không rõ số nào là số dòng, số nào là nội dung, nên chưa sửa gì. "
        'Số dòng chỉ có trong kết quả đọc, không có trong file: gửi lại cả hai đoạn không kèm số.'
    )


# ----- the replacement -----


def _specials(text: str) -> List[str]:
    return [char for char in text if char in _PLAIN]


def _in_file_typography(page: _Page, span: Span, old: str, new: str) -> str:
    """`new` with the plain form of each typographic character that old text used where the file
    has the plain one, so curly quotes do not enter code by accident."""
    marks = set(_specials(old)).intersection(new)
    if not marks:
        return new
    passage = page.flat[span[0] : span[1]]
    stood_for: Dict[str, set] = {}
    old_rows = _split_rows(old)
    opener = page.opener_at(span[0])
    for row, real, row_opener in zip(old_rows, passage.split('\n'), _row_openers(old_rows, opener)):
        for mark, plain in _pair_up(row, real, row_opener) or ():
            stood_for.setdefault(mark, set()).add(plain)
    for mark in marks.intersection(_BLANKS):  # squeezed runs leave no pairs
        stood_for[mark] = {mark if mark in passage else ' '}
    forms = {mark: min(stood_for[mark]) for mark in marks if len(stood_for.get(mark, ())) == 1}
    new_rows = new.split('\n')
    openers = _row_openers(new_rows, opener)
    return '\n'.join(_plain_row(row, at, forms) for row, at in zip(new_rows, openers))


def _plain_row(row: str, opener: str, forms: Dict[str, str]) -> str:
    """A row of new text with `forms` applied, unless that would move the border of a literal:
    then what stands between plain quotes was meant as typed, and only the rest is changed."""
    table = str.maketrans(forms)
    plain = row.translate(table)
    literals = _literals(row, opener)[0]
    # An opening quote that seems to close a literal is really a quote inside a quote.
    nested = any(
        end - start > 1
        and row[start] == row[end - 1] in ('\u201c', '\u2018')
        and row[start : start + 3] != row[start] * 3
        for start, end, _ in literals
    )
    if not nested and _pair_up(row, plain, opener) is not None:
        return plain
    parts, done = [], 0
    for start, end, _ in literals:
        if row[start] not in _PLAIN or (opener and start == 0):
            parts += [row[done:start].translate(table), row[start:end]]
            done = end
    plain = ''.join(parts) + row[done:].translate(table)
    if nested or _pair_up(row, plain, opener) is None:
        raise _Refused(
            'new_string có nháy cong lồng trong một chuỗi cũng mở bằng nháy cong, nên không rõ '
            f'nháy nào thuộc về code. Chưa sửa gì. Dòng đó là:\n{row.strip()[:200]}\n'
            'Gửi lại với nháy thẳng ở hai đầu chuỗi, nháy cong chỉ để bên trong nếu cần.'
        )
    return plain


def _fitted(page: _Page, span: Span, old: str, new: str) -> Tuple[int, int, str]:
    """(start, end, text) that puts `new` at a place found by a non-verbatim match."""
    start, end = span
    first, last = page.row_at(start), page.row_at(end)
    real_rows = page.rows[first : last + 1]
    new = _in_file_typography(page, span, old, new)
    if start == page.starts[first] and end == page.row_end(last):
        if not new and old.endswith('\n'):
            return start, min(end + 1, len(page.flat)), ''
        # The line break after the passage stays in the file, so new text must not bring its own.
        return start, end, _reindent(new.removesuffix('\n'), _split_rows(old), real_rows)
    if '\n' in new:
        raise _Refused(
            f'old_string chỉ là một phần của dòng {first + 1} và lệch khoảng trắng hoặc kiểu chữ '
            'so với file, nên không đặt chắc chắn được new_string nhiều dòng. Chưa sửa gì. '
            f'Chép nguyên cả dòng làm old_string:\n{_listed(page, first)}'
        )
    return start, end, _reindent(new, [old], real_rows) if old[0] in _BLANKS else new


def _placed(page: _Page, span: Span, old: str, new: str) -> Tuple[int, int, str]:
    """(start, end, text) for a verbatim place: `new` as typed, except when old text began after
    the indentation of its line.

    The further lines of `new` are then written either as they stand in the file, or relative to
    a first line without indentation. Taking one for the other silently moves code to another
    block, so the relative reading is used only when the other one makes no sense."""
    start, end = span
    first = page.row_at(start)
    before = page.flat[page.starts[first] : start]
    new_rows = new.split('\n')
    later = [len(_indent(row)) for row in new_rows[1:] if row.strip(_BLANKS)]
    if not before or before.strip(_BLANKS) or not later:
        return start, end, new
    real_rows = page.rows[first : page.row_at(end) + 1]
    own, depth = len(_indent(old)), len(_indent(real_rows[0]))
    opens = new_rows[0].rstrip(_BLANKS).endswith((':', '(', '[', '{'))
    nested_wrong = opens and later[0] <= depth  # a block that is not deeper than what opens it
    old_later = [len(_indent(row)) for row in old.split('\n')[1:] if row.strip(_BLANKS)]
    if min(later) >= min(old_later or [depth]) and not nested_wrong:
        return start, end, new
    # A blank line first often means a new block at the outer level, not a neighbour.
    neighbour = not opens and later[0] == own and new_rows[1].strip(_BLANKS)
    if old_later or not (neighbour or (nested_wrong and later[0] > own)):
        raise _Refused(
            f'old_string bắt đầu sau phần thụt lề của dòng {first + 1} ({depth} ký tự), nên các '
            'dòng sau của new_string có thể hiểu là thụt theo file hoặc theo dòng đầu. '
            'Chưa sửa gì. Gửi lại cả hai đoạn bắt đầu từ đầu dòng, đủ thụt lề như trong file:\n'
            + _listed(page, first)
        )
    return page.starts[first], end, _reindent(new, [old], real_rows[:1])


def _apart(spans: List[Span]) -> List[Span]:
    """The spans kept when walking from the top and continuing after the end of each."""
    kept: List[Span] = []
    for span in spans:
        if not kept or span[0] >= kept[-1][1]:
            kept.append(span)
    return kept


def _apply(page: _Page, edits: List[Tuple[int, int, str]]) -> str:
    out, done = [], 0
    for start, end, text in edits:
        if '\n' in text:
            text = text.replace('\n', page.line_break(start))
        out += [page.raw[done : page.raw_at(start)], text]
        done = page.raw_at(end)
    return ''.join(out) + page.raw[done:]


_WORD = re.compile(r'\d+(?:\.\d+)+|[\w\u0300-\u036f]+')
_PLACES_CHECKED = 2000  # looking for cut words in more places would only cost time


def _word_across(text: str, offset: int) -> str:
    """The word or number that `offset` cuts in two, or ''."""
    base = max(0, offset - 40)
    for hit in _WORD.finditer(text[base : offset + 40]):
        if hit.start() < offset - base < hit.end():
            return hit.group()
    return ''


def _cut_words(page: _Page, spans: List[Span]) -> List[str]:
    """Up to three words that a verbatim edit changes only a part of."""
    offsets = chain.from_iterable(spans[:_PLACES_CHECKED])
    words = dict.fromkeys(_word_across(page.flat, offset) for offset in offsets)
    return [word for word in words if word][:3]


def _already_inside(page: _Page, found: _Found, new: str) -> bool:
    """Is every place of old text already part of new text (an anchor line sent again)?"""
    if not found.exact or found.old not in new:
        return False
    starts = [start for start, _ in _occurrences(page.flat, new)]
    for start, end in found.spans:
        nearest = bisect_right(starts, start) - 1
        if nearest < 0 or starts[nearest] + len(new) < end:
            return False
    return True


def _kind(page: _Page, found: _Found) -> str:
    if found.kind or found.exact:
        return found.kind or 'exact'
    ours = _specials(found.old)
    same = all(_specials(page.flat[start:end]) == ours for start, end in found.spans)
    return 'layout' if same else 'typography'


def tim_khop(content: str, pattern: str, replace_all: bool = False) -> Tuple[List[Span], str]:
    """The places of `pattern` in `content` and the outcome kind; ([], '') when it is nowhere."""
    page, old = _Page(content or ''), (pattern or '').replace('\r\n', '\n')
    try:
        found = _locate(page, old, replace_all) if old.strip() else None
    except _Refused:
        found = None
    if not found or not found.spans:
        return [], ''
    spans = [(page.raw_at(start), page.raw_at(end)) for start, end in _apart(found.spans)]
    return spans, _kind(page, found)


def _outcome(content: str, places: int = 0, kind: str = '', cut_words=()) -> dict:
    return {
        'ok': True,
        'content': content,
        'so_cho': places,
        'chien_luoc': kind,
        'khong_doi': not places,
        'giua_tu': list(cut_words),
    }


def thay_the(content: str, old: str, new: str, replace_all: bool = False) -> dict:
    """Replace `old` with `new` in `content`. No disk, never raises: a refusal is `ok` False with
    the reason in `loi`. `giua_tu` lists words the edit changed only a part of."""
    page = _Page(content or '')
    old, new = ((text or '').replace('\r\n', '\n') for text in (old, new))
    try:
        return _edited(page, old, new, replace_all)
    except _Refused as refusal:
        return {'ok': False, 'loi': str(refusal)}


def _refuse_equal(old: str, new: str) -> None:
    if old == new:
        raise _Refused(
            'old_string và new_string giống hệt nhau nên không có gì để sửa. '
            'old_string là đoạn đang có, new_string là đoạn muốn thay vào.'
        )


def _edited(page: _Page, old: str, new: str, replace_all: bool) -> dict:
    if not old.strip():
        raise _Refused('old_string rỗng. Truyền đúng đoạn chữ đang có trong file cần thay.')
    _refuse_equal(old, new)
    found = _locate(page, old, replace_all)
    if not found.spans:
        raise _Refused(_explain_absent(page, found, new))
    new = _read_new(found, new)
    _refuse_equal(found.old, new)
    if _already_inside(page, found, new):
        return _outcome(page.raw)
    if len(found.spans) > 1 and not replace_all:
        raise _Refused(
            f'old_string có ở {len(found.spans)} chỗ trong file, chưa rõ cần sửa chỗ nào nên chưa '
            'sửa gì. Sửa một chỗ: thêm vào old_string dòng ở trên hay dưới mà chỉ chỗ đó có. '
            'Sửa mọi chỗ: truyền replace_all=true.\n'
            + _listed_places(page, found.spans)
        )
    if found.clashes and replace_all:
        raise _Refused(
            'Chưa sửa chỗ nào: có chỗ cùng chữ nhưng thụt lề khác old_string nên không sửa chắc '
            f'chắn được:\n{_listed(page, found.clashes[0])}\n'
            'Sửa riêng từng chỗ, chép nguyên văn từ naota_read_file.'
        )
    spans = _apart(found.spans)
    kind = _kind(page, found)
    if found.exact:
        edits = [_placed(page, span, found.old, new) for span in spans]
        if any(edit[:2] != span for edit, span in zip(edits, spans)):
            kind = 'layout'
            if found.old in new and all(page.flat.startswith(text, at) for at, _, text in edits):
                return _outcome(page.raw)
        content = _apply(page, edits)
    else:
        content = _apply(page, [_fitted(page, span, found.old, new) for span in spans])
        removed = not new and found.old.endswith('\n')
        if removed and content.endswith('\n') and not page.raw.endswith('\n'):
            # The last line went away whole; the file still has no final line break.
            content = content[:-1].removesuffix('\r')
    if content == page.raw:
        return _outcome(content)
    words = _cut_words(page, spans) if found.exact else ()
    return _outcome(content, len(spans), kind, words)


# ----- explaining a refusal -----
# Likeness is used below and only below: it picks what to SHOW, never where to write.

_HINT_CHARS = 1500
_LISTED_CHARS = 300
_NEAR_ENOUGH = 0.45


def _listed(page: _Page, number: int) -> str:
    row = page.rows[number]
    if len(row) > _LISTED_CHARS:
        row = row[:_LISTED_CHARS] + f' … [dòng dài {len(row):,} ký tự, đã cắt]'
    return f'L{number + 1}: {row}'


def _surroundings(page: _Page, number: int) -> str:
    """The line that opens the block around a row, else the nearest line of text above it."""
    depth = len(_indent(page.rows[number]))
    above = ''
    for at in range(number - 1, -1, -1):
        row = page.rows[at]
        if not row.strip(_BLANKS):
            continue
        if len(_indent(row)) < depth:
            return f'trong khối L{at + 1}: {row.strip()[:100]}'
        above = above or f'ngay dưới L{at + 1}: {row.strip()[:100]}'
        if not depth:
            break
    return above or 'ở đầu file'


def _listed_places(page: _Page, spans: List[Span]) -> str:
    """Each place with the block it is in, which is what tells look-alikes apart. Eight are enough
    to choose from and still short to read."""
    lines = []
    for start, _ in spans[:8]:
        number = page.row_at(start)
        lines += [_listed(page, number), f'    ({_surroundings(page, number)})']
    if len(spans) > 8:
        lines.append(f'… và {len(spans) - 8} chỗ nữa.')
    return '\n'.join(lines)


def _as_read(old: str, new: str) -> Tuple[str, str]:
    """Both texts as they were probably meant, for looking around when old text is nowhere."""
    if _escaped_breaks(old):
        return _unescape(old) or old, new if '\n' in new else _unescape(new) or new
    first, bare = _drop_numbers(old)
    if first > 0 and bare.strip():
        new_first, bare_new = _drop_numbers(new)
        return bare, bare_new if new_first == first else new
    return old, new


def _whole_places(page: _Page, text: str) -> List[int]:
    """Rows where `text` stands as whole lines, nested the same way."""
    rows = _split_rows(text)
    return [
        first
        for first in _matching_rows(page, rows)
        if not _indent_clash(rows, page.rows[first : first + len(rows)])
    ]


def _row_of_new(page: _Page, new: str) -> Optional[int]:
    """A row that already holds `new`, not counting pieces of longer words."""
    if not new.strip():
        return None
    for start, end in _occurrences(page.flat, new)[:_PLACES_CHECKED]:
        if not (_word_across(page.flat, start) or _word_across(page.flat, end)):
            return page.row_at(start)
    return next(iter(_whole_places(page, new)), None)


def _folded(text: str) -> str:
    """One spelling of accents and case, so near misses in those are still found."""
    return unicodedata.normalize('NFC', text).lower()


def _votes(page: _Page, rows: List[str]) -> Counter:
    """Points for each row of the file where a passage like `rows` could start."""
    votes: Counter = Counter()
    longest = sorted(range(len(rows)), key=lambda index: -len(rows[index].strip()))[:40]
    loose = {rows[index].translate(_LOOSE): index for index in reversed(longest)}
    loose.pop('', None)
    for number, key in enumerate(page.loose_rows):
        if key in loose:
            votes[number - loose[key]] += 5 + min(len(key), 40)
    view = _folded(page.flat)
    breaks = [hit.start() for hit in re.finditer('\n', view)]
    for index in longest[:4]:
        words = set(re.findall(r'\w+', _folded(rows[index])))
        for word in sorted(words, key=lambda text: (-len(text), text))[:10]:
            at, seen = view.find(word), -1
            for _ in range(500):  # a word found everywhere says nothing about where
                if at < 0:
                    break
                number = bisect_left(breaks, at)
                if number != seen:
                    votes[number - index] += min(len(word), 5)
                seen = number
                at = view.find(word, at + len(word))
    return votes


def _nearest(page: _Page, rows: List[str]) -> List[int]:
    """First rows of the text most like `rows`: up to three for one line, one for a passage."""
    votes = _votes(page, rows)
    limit = len(page.rows)
    ranked = sorted((-points, first) for first, points in votes.items() if 0 <= first < limit)
    wanted = _folded('\n'.join(rows).strip())[:400]
    loose = {row.translate(_LOOSE) for row in rows if re.search(r'\w', row)}
    near = []
    for points, first in ranked[:20]:
        real = _folded('\n'.join(page.rows[first : first + len(rows)]).strip())[:400]
        score = difflib.SequenceMatcher(None, wanted, real, autojunk=False).ratio()
        shared = loose.intersection(page.loose_rows[first : first + len(rows)])
        if score >= _NEAR_ENOUGH or shared:
            near.append((-score if len(rows) == 1 else points, first))
    return [first for _, first in sorted(near)[: 3 if len(rows) == 1 else 1]]


def _row_difference(old: str, real: str) -> str:
    """What separates two lines, in words."""
    old_text, real_text = (_BLANK_RUN.sub(' ', row).strip() for row in (old, real))
    if old_text == real_text:
        return 'khác khoảng trắng bên trong một chuỗi chữ'
    if unicodedata.normalize('NFC', old_text) == unicodedata.normalize('NFC', real_text):
        return 'nhìn giống hệt nhưng chữ có dấu được ghép theo kiểu Unicode khác (dựng sẵn, tổ hợp)'
    if old_text.replace(' ', '') == real_text.replace(' ', ''):
        return 'một bên có khoảng trắng, bên kia không có'
    ours, theirs = (re.findall(r'\w+|\S', row)[:400] for row in (old, real))
    blocks = difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_opcodes()
    for change, start, end, real_start, real_end in blocks:
        typed = ' '.join(ours[start:end])[:80]
        there = ' '.join(theirs[real_start:real_end])[:80]
        if change == 'delete':
            return f"old_string có '{typed}' mà file không có"
        if change == 'insert':
            return f"file có '{there}' mà old_string không có"
        if change == 'replace':
            return f"old_string ghi '{typed}', file ghi '{there}'"
    return 'khác nhau ở ký tự khó thấy'


def _first_difference(page: _Page, rows: List[str], first: int) -> Tuple[int, str]:
    """(row of the file, sentence) for the first line where `rows` leaves the file."""
    loose = [row.translate(_LOOSE) for row in rows]
    openers = _row_openers(rows, page.openers[first])
    for index, row in enumerate(rows):
        number = first + index
        if number >= len(page.rows):
            return number - 1, f'Từ dòng {index + 1} của old_string thì file đã hết.'
        if _pair_up(row, page.rows[number], openers[index]) is not None:
            continue
        if not any(loose[index:]):
            return number, 'old_string có thêm dòng trống ở cuối mà file không có.'
        if loose[index] != page.loose_rows[number]:
            if loose[index] in page.loose_rows[number + 1 : number + 4]:
                return number, f'File có thêm dòng L{number + 1} mà old_string không có.'
            if page.loose_rows[number] in loose[index + 1 : index + 4]:
                return number, f'Dòng {index + 1} của old_string không có trong file.'
        reason = _row_difference(row, page.rows[number])
        return number, f'Dòng {index + 1} của old_string khác L{number + 1}: {reason}.'
    return first, ''


def _shown(page: _Page, numbers) -> str:
    """The rows as `L<number>: text`, up to the size a hint may have."""
    lines, size = [], 0
    for number in numbers:
        line = _listed(page, number)
        size += len(line) + 1
        if size > _HINT_CHARS:
            lines.append('… [đoạn còn dài, đã cắt]')
            break
        lines.append(line)
    return '\n'.join(lines)


def _near_text(page: _Page, clashes: List[int], rows: List[str]) -> List[str]:
    """The first difference and the real text around it, or [] when nothing is near."""
    if clashes:
        first = clashes[0]
        reason = _indent_clash(rows, page.rows[first : first + len(rows)])
        shown = _shown(page, range(first, first + len(rows)))
        return [f'Chữ giống đoạn từ dòng {first + 1} nhưng {reason}. Đoạn thật trong file:', shown]
    near = _nearest(page, rows)
    if not near:
        return []
    at, reason = _first_difference(page, rows, near[0])
    if len(rows) > 1:
        numbers = range(near[0], min(near[0] + len(rows), len(page.rows)))
        if sum(len(page.rows[number]) + 8 for number in numbers) > _HINT_CHARS:
            numbers = range(max(near[0], at - 2), numbers.stop)  # keep the difference in view
        near = numbers
    return list(filter(None, [reason, 'Chỗ gần giống nhất trong file:', _shown(page, near)]))


def _explain_absent(page: _Page, found: _Found, new: str) -> str:
    old, new = _as_read(found.old, new)
    parts = ['Không tìm thấy old_string trong file.']
    if _escaped_breaks(found.old):
        parts.append(
            'old_string có \\n ở dạng hai ký tự (gạch chéo và chữ n). '
            'Nếu ý là xuống dòng thì gửi lại với xuống dòng thật.'
        )
    row = _row_of_new(page, new)
    if row is not None:
        parts.append(
            f'new_string thì đang có ở dòng {row + 1}, nhưng không chắc đó là chỗ cần sửa: '
                'đọc lại rồi quyết định, đừng coi là đã sửa xong.'
        )
    clashes = found.clashes if old == found.old else _find(page, old).clashes
    parts += _near_text(page, clashes, _split_rows(old))
    parts.append(
        'Chép lại old_string NGUYÊN VĂN từ kết quả naota_read_file (bỏ phần số dòng "N|").'
    )
    return '\n'.join(parts)


# ----- diff -----


def _diff_rows(text: str) -> List[str]:
    rows = text.split('\n')
    return [row + '\n' for row in rows[:-1]] + list(filter(None, rows[-1:]))


def _shared_rows(before, after) -> int:
    """How many rows two sequences share at their start."""
    count = 0
    for one, other in zip(before, after):
        if one != other:
            break
        count += 1
    return count


def diff_ngan(truoc: str, sau: str, ten: str, tran: int = 4000) -> str:
    """A short unified diff. The unchanged top and bottom of the file are cut off first, because
    difflib takes seconds on a big file."""
    before, after = _diff_rows(truoc), _diff_rows(sau)
    skipped = max(0, _shared_rows(before, after) - 3)
    before, after = before[skipped:], after[skipped:]
    tail = max(0, _shared_rows(reversed(before), reversed(after)) - 3)
    before, after = before[: len(before) - tail], after[: len(after) - tail]
    lines = []
    for line in difflib.unified_diff(before, after, 'a/' + ten, 'b/' + ten, n=2):
        if line.startswith('@@'):
            line = re.sub(r'(?<=[-+])\d+', lambda hit: str(int(hit[0]) + skipped), line)
        lines.append(line.removesuffix('\n').removesuffix('\r') + '\n')
    diff = ''.join(lines)
    if len(diff) <= tran:
        return diff
    return diff[:tran] + f'\n… [diff dài {len(diff):,} ký tự, đã cắt]'


# ----- syntax check after an edit -----


def _parser_for(suffix: str):
    """A function that raises on invalid text of this file type, or None when we cannot check it
    in process (unknown type, or the parser is not installed)."""
    if suffix == '.py':
        return ast.parse
    if suffix == '.json':
        return json.loads
    if suffix == '.toml':
        try:
            import tomllib
        except ImportError:  # Python older than 3.11
            return None
        return tomllib.loads
    if suffix in ('.yaml', '.yml'):
        # Through fastyaml like the rest of the server (the C loader when present). A file with
        # several documents (---) fails both before and after the edit, so kiem_loi_moi stays quiet.
        try:
            import fastyaml
        except ImportError:
            return None
        return fastyaml.safe_load
    return None


def _syntax_error(suffix: str, text: str, name: str) -> Optional[str]:
    """The syntax error of `text` for its file type, or None."""
    parse = _parser_for(suffix)
    try:
        if parse is ast.parse:
            ast.parse(text, filename=name)
        elif parse is not None:
            parse(text)
    except SyntaxError as exc:
        return f'dòng {exc.lineno}: {exc.msg}'
    except Exception as exc:
        return str(exc).split('\n')[0][:300]
    return None


def _node_error(text: str) -> Optional[str]:
    node = shutil.which('node')
    if not node:
        return None
    handle, scratch = tempfile.mkstemp(suffix='.js')
    try:
        with os.fdopen(handle, 'w', encoding='utf-8') as sink:
            sink.write(text)
        checked = subprocess.run(
            [node, '--check', scratch],
            capture_output=True,
            text=True,
            timeout=15,
            encoding='utf-8',
            errors='replace',
            creationflags=winproc.no_window(),
        )
        if checked.returncode == 0:
            return None
        # Lines naming the scratch file only say where it lives; the message is elsewhere.
        useful = [
            line
            for line in (checked.stderr or '').splitlines()
            if line.strip() and scratch not in line
        ]
        return (useful[0] if useful else 'node --check báo lỗi')[:300]
    except Exception:
        return None
    finally:
        with contextlib.suppress(OSError):
            os.unlink(scratch)


def kiem_loi_moi(p: Path, truoc: str, sau: str) -> str:
    """A warning when this edit INTRODUCED a syntax error, '' otherwise.

    An error that was already there is not reported: pointing at someone else's old mistake sends
    the model off fixing what nobody asked for and away from its actual task."""
    suffix = p.suffix.lower()
    through_node = suffix in ('.js', '.mjs', '.cjs')

    def check(text):
        return _node_error(text) if through_node else _syntax_error(suffix, text, p.name)

    after = check(sau)
    if not after:
        return ''
    if truoc and check(truoc):
        return ''
    return (
        f'\nCẢNH BÁO: sau lần sửa này file có lỗi cú pháp ({after}). '
        'Trước khi sửa thì không có lỗi này, nên gần như chắc chắn do đoạn vừa thay. Sửa lại ngay.'
    )


# ----- searching code -----
# Folders never worth searching: installed dependencies, caches, git history. Going in floods the
# results with junk and takes tens of seconds on a Node repository.
BO_QUA_THU_MUC = {
    # version control and side checkouts
    '.git', '.worktrees',
    # installed packages and virtual environments
    'node_modules', '.venv', 'venv', '.tox',
    # caches left by Python tools
    '__pycache__', '.mypy_cache', '.pytest_cache', '.ruff_cache', '.cache',
    # build output of JavaScript and JVM projects
    '.next', '.nuxt', '.gradle', 'target',
    # editor settings
    '.idea',
}
_SEARCH_MAX_BYTES = 2_000_000
TIM_MAC_DINH = 50
TIM_TOI_DA = 500
_GLOB_CHARS = '*?['


def _looks_binary(path: Path) -> bool:
    try:
        with open(path, 'rb') as handle:
            head = handle.read(8192)
    except OSError:
        return True
    return b'\0' in head


def _walk_files(root: Path):
    for folder, subfolders, names in os.walk(root):
        subfolders[:] = sorted(name for name in subfolders if name not in BO_QUA_THU_MUC)
        for name in sorted(names):
            yield Path(folder) / name


def _glob_matches(rel: str, glob: str) -> bool:
    base = rel.rsplit('/', 1)[-1]
    return not glob or fnmatch.fnmatch(base, glob) or fnmatch.fnmatch(rel, glob)


def _compile_search(source: str):
    """The pattern as a regex; text that is not a valid regex is searched literally."""
    try:
        return re.compile(source)
    except re.error:
        return re.compile(re.escape(source))


def _name_matches(rel: str, pattern: str, regex) -> bool:
    """File-name search: a glob when the pattern has glob characters, a regex otherwise."""
    if any(char in pattern for char in _GLOB_CHARS):
        return _glob_matches(rel, pattern)
    return bool(regex.search(rel))


def _rg_command(rg: str, pattern: str, target: str, file_glob: str, around: int) -> List[str]:
    # rg skips node_modules by itself only inside a git repository with a .gitignore. Excluding the
    # same folders as the Python walk, explicitly, makes both paths give the same result.
    excluded = []
    for folder in sorted(BO_QUA_THU_MUC):
        excluded += ['--glob', '!' + folder]
    if target == 'files':
        return [rg, '--files', '--hidden', *excluded]
    # --null: the path ends with a NUL byte, so it can be told from the text after it.
    command = [rg, '--line-number', '--with-filename', '--null', '--no-heading']
    command += ['--color', 'never', '--hidden']
    command += ['--max-filesize', '2M', *excluded]
    if around:
        command += ['-C', str(around)]
    if file_glob:
        command += ['--glob', file_glob]
    return command + ['-e', pattern]


_RG_ROW = re.compile(r'(\d+)([:-])')


def _rg_rows(output: str, hidden) -> List[str]:
    """rg's `path NUL number:text` lines as `path:number:text`, without the files `hidden` names."""
    rows, path, known, skipping = [], '', {}, False
    for line in filter(None, output.splitlines()):
        head, nul, rest = line.partition('\0')
        if not nul:
            if not (skipping and line == '--'):
                rows.append(line)
            continue
        path = head
        if path not in known:
            known[path] = hidden(path)
        skipping = known[path]
        if skipping:
            continue
        mark = _RG_ROW.match(rest)
        shown = path.replace('\\', '/') if os.sep == '\\' else path
        rows.append(f"{shown.removeprefix('./')}{mark.group(2) if mark else ':'}{rest}")
    return rows


def _tim_rg(
    rg: str,
    goc: Path,
    pattern: str,
    target: str,
    glob: str,
    context: int,
    hien_thi: Path,
    hidden=lambda rel: False,
) -> Optional[List[str]]:
    """Search with ripgrep, run FROM `hien_thi` so rg prints relative paths itself. None when rg
    fails, so the caller falls back to the Python search."""
    try:
        where = os.path.relpath(goc, hien_thi)
    except ValueError:  # another drive on Windows
        where = str(goc)
    # ALWAYS pass a path, even ".": without one, and with stdin not a terminal, rg reads STDIN
    # instead of the folder and reports "nothing found" very convincingly.
    command = _rg_command(rg, pattern, target, glob, context) + ['--', where or '.']
    try:
        done = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            encoding='utf-8',
            errors='replace',
            cwd=str(hien_thi),
            stdin=subprocess.DEVNULL,
            creationflags=winproc.no_window(),
        )
    except Exception:
        return None
    if done.returncode not in (0, 1):
        # A regex rg does not understand: try once more as plain text.
        bad_regex = 'regex' in (done.stderr or '').lower()
        if target != 'files' and bad_regex and pattern != re.escape(pattern):
            return _tim_rg(rg, goc, re.escape(pattern), target, glob, context, hien_thi, hidden)
        return None
    if target != 'files':
        return _rg_rows(done.stdout or '', hidden)
    results = []
    for line in filter(None, (done.stdout or '').splitlines()):
        line = line.removeprefix('./')
        results.append(line.replace('\\', '/') if os.sep == '\\' else line)
    if target == 'files':
        regex = None if any(char in pattern for char in _GLOB_CHARS) else _compile_search(pattern)
        results = [
            rel
            for rel in results
            if _name_matches(rel, pattern, regex) and _glob_matches(rel, glob)
        ]
    return results


def _hit_rows(rel: str, rows: List[str], index: int, context: int) -> List[str]:
    """The output rows for the match on line `index`: one row, or its context block."""
    if not context:
        return [f'{rel}:{index + 1}:{rows[index][:300]}']
    block = []
    for near in range(max(0, index - context), min(len(rows), index + context + 1)):
        mark = ':' if near == index else '-'
        block.append(f'{rel}{mark}{near + 1}{mark}{rows[near][:300]}')
    return block + ['--']


def _grep_file(path: Path, rel: str, regex, context: int) -> List[str]:
    """Matching lines of one file as `rel:N:line` (with context: grep's `-` / `:` markers and a
    `--` separator after each group). [] for big, binary or unreadable files."""
    try:
        if path.stat().st_size > _SEARCH_MAX_BYTES or _looks_binary(path):
            return []
        rows = path.read_text(encoding='utf-8', errors='replace').split('\n')
    except OSError:
        return []
    hits: List[str] = []
    for index, row in enumerate(rows):
        if regex.search(row):
            hits.extend(_hit_rows(rel, rows, index, context))
    return hits


def tim(
    goc: Path,
    pattern: str,
    target: str = 'content',
    file_glob: str = '',
    limit: int = TIM_MAC_DINH,
    offset: int = 0,
    context: int = 0,
    hien_thi: Optional[Path] = None,
    dung_rg: bool = True,
    giau: Optional[Callable[[str], bool]] = None,
) -> str:
    """Search file contents (`content`) or file names (`files`); returns text for the model.

    `hien_thi`: the folder paths are printed relative to (paths the model can reuse with the other
    tools). `giau`: says of a full path that its lines hold keys; such a file is left out of a
    content search and named at the end, so nobody concludes that the word is nowhere."""
    query = str(pattern or '')
    if not query:
        return 'ERROR: thiếu pattern.'
    by_name = str(target or '').lower() in ('files', 'file', 'ten', 'name')
    target = 'files' if by_name else 'content'
    limit = _bounded_int(limit, TIM_MAC_DINH, 1, TIM_TOI_DA)
    offset = _bounded_int(offset, 0, 0)
    context = _bounded_int(context, 0, 0, 10)
    root = Path(goc)
    shown_from = Path(hien_thi or root)
    one_file = root.is_file()
    if not one_file and not root.is_dir():
        return f"ERROR: không có thư mục hay file '{root.name}'."
    single = [root] if one_file else None

    withheld: List[str] = []

    def hidden(rel: str) -> bool:
        secret = bool(giau) and giau(os.path.join(str(shown_from), rel))
        if secret:
            withheld.append(rel.replace('\\', '/').removeprefix('./'))
        return secret

    found: Optional[List[str]] = None
    rg = shutil.which('rg') if dung_rg else None
    if rg and single is None:
        found = _tim_rg(rg, root, query, target, file_glob, context, shown_from, hidden)

    if found is None:
        found = []
        regex = _compile_search(query)
        # Enough rows for this page and one more (with context each hit takes several rows).
        enough = (offset + limit + 1) * (2 * context + 2 if context else 1)
        for path in single if single is not None else _walk_files(root):
            try:
                rel = os.path.relpath(path, shown_from).replace('\\', '/')
            except ValueError:
                rel = str(path)
            if not _glob_matches(rel, file_glob):
                continue
            if target != 'files' and hidden(rel):
                continue
            if target != 'files':
                found.extend(_grep_file(path, rel, regex, context))
            elif _name_matches(rel, query, regex):
                found.append(rel)
            if len(found) >= enough:
                break

    total = len(found)
    page = found[offset : offset + limit]
    note = ''
    if withheld:
        names = ', '.join(withheld[:5]) + (', …' if len(withheld) > 5 else '')
        note = f'\n[không tìm trong file chứa khoá bí mật: {names}]'
    if not page:
        if offset == 0:
            return '(không tìm thấy gì)' + note
        return f'(hết kết quả, chỉ có {total} dòng)'
    text = '\n'.join(row[:400] for row in page)
    if total > offset + limit:
        text += f'\n… [còn kết quả. Xem tiếp: offset={offset + limit}]'
    return text + note


# ----- one complete edit: read, compute, write, report -----


def _write_atomically(path: Path, text: str) -> None:
    """Write through a temp file next to `path`, keep its permissions, then swap it in."""
    scratch = path.with_name(f'.{path.name}.naota-{os.getpid()}-{int(time.time() * 1000)}.tmp')
    try:
        with open(scratch, 'w', encoding='utf-8', newline='') as sink:
            sink.write(text)
            sink.flush()
            os.fsync(sink.fileno())
        with contextlib.suppress(OSError):
            os.chmod(scratch, path.stat().st_mode)
        os.replace(scratch, path)
    except Exception:
        with contextlib.suppress(Exception):
            scratch.unlink()
        raise


_EDIT_MAX_BYTES = 5_000_000
_BOM = '\ufeff'
_EDIT_LOCK = threading.Lock()  # two edits of one file at once would lose the first
_REFUSALS: Dict[Tuple[str, str], int] = {}  # refusals in a row by (session, file)
_REFUSALS_CAP = 1024

# What the last edits left in their file, by (session, file, edit). When the same call comes again
# this tells a repeat from an edit that was never made; that the new text exists somewhere does not.
_EDITS: Dict[Tuple[str, str, str], str] = {}
_EDITS_CAP = 200
_TRACE_CHARS = 20_000  # together at most 4 MB; a larger edit is just not recognised

_KIND_NOTES = {
    'layout': 'chỉ khác khoảng trắng hoặc thụt lề, đã viết theo thụt lề của file',
    'typography': 'khác ký tự kiểu chữ như nháy cong, gạch dài, dấu ba chấm, dấu cách đặc biệt',
    'escaped_breaks': '\\n gửi dạng hai ký tự đã được hiểu là xuống dòng thật',
    'line_numbers': 'đã bỏ phần số dòng "N|" chép từ naota_read_file',
}


_KEPT_CLOSED = 'File này chứa khoá bí mật nên không trích nội dung ra đây.'


def _count_refusal(key: Tuple[str, str]) -> str:
    """Count one more refusal; from the third in a row, the advice to read the file again."""
    with _READS_LOCK:
        count = _REFUSALS.pop(key, 0) + 1
        _REFUSALS[key] = count
        while len(_REFUSALS) > _REFUSALS_CAP:
            del _REFUSALS[next(iter(_REFUSALS))]
    if count < 3:
        return ''
    return (
        f'\nĐã hỏng {count} lần liên tiếp trên file này: đọc lại file (naota_read_file) '
        'rồi chép old_string NGUYÊN VĂN từ output đó.'
    )


def _trace(before: str, after: str) -> str:
    """The changed rows of `after` with one row on either side."""
    old_rows, rows = (text.replace('\r\n', '\n').split('\n') for text in (before, after))
    top = _shared_rows(old_rows, rows)
    shorter = min(len(old_rows), len(rows)) - top
    bottom = min(shorter, _shared_rows(reversed(old_rows), reversed(rows)))
    return '\n'.join(rows[max(0, top - 1) : len(rows) - bottom + 1])


def _edit_id(key: Tuple[str, str], *call) -> Tuple[str, str, str]:
    return (*key, hashlib.sha256(repr(call).encode()).hexdigest())


def _made_before(edit_id: Tuple[str, str, str], text: str, old: str) -> bool:
    """Did this very call succeed earlier, is its result still in place, and is no other verbatim
    place of old text left to edit?"""
    trace = _EDITS.get(edit_id, '')
    old, text = (part.replace('\r\n', '\n') for part in (old, text))
    around = f'\n{text}\n'.split(f'\n{trace}\n')
    left_over = any(old in f'\n{part}\n' for part in around)
    return bool(trace.strip()) and len(around) == 2 and not left_over


def _remember_edit(edit_id: Tuple[str, str, str], before: str, after: str) -> None:
    trace = _trace(before, after)
    _EDITS.pop(edit_id, None)
    if len(trace) <= _TRACE_CHARS:
        _EDITS[edit_id] = trace
        while len(_EDITS) > _EDITS_CAP:
            del _EDITS[next(iter(_EDITS))]


def _read_for_edit(path: Path, name: str) -> str:
    """The text of the file, or the refusal the model should see."""
    if not path.is_file():
        raise _Refused(
            f"không có file '{name}'. Tạo file mới thì dùng naota_write_file, "
            'naota_edit_file chỉ sửa file đã có.'
        )
    try:
        if path.stat().st_size > _EDIT_MAX_BYTES:
            raise _Refused(f"'{name}' lớn hơn 5 MB, không sửa bằng tool này.")
        return path.read_bytes().decode('utf-8')
    except UnicodeDecodeError:
        raise _Refused(
            f"'{name}' không phải file chữ UTF-8 nên không sửa được bằng tool này."
        ) from None
    except OSError as exc:
        raise _Refused(f"không đọc được '{name}': {exc}") from None


def _edit_file(
    key: Tuple[str, str], path: Path, old: str, new: str, replace_all: bool, name: str
) -> Tuple[str, dict]:
    """Read, replace, write. Returns (text before, result of thay_the), without the BOM. The caller
    holds `_EDIT_LOCK`."""
    text = _read_for_edit(path, name)
    before = text.removeprefix(_BOM)
    old, new = ((part or '').removeprefix(_BOM) for part in (old, new))
    edit_id = _edit_id(key, old, new, bool(replace_all))
    if _made_before(edit_id, before, old):
        return before, _outcome(before)
    result = thay_the(before, old, new, replace_all)
    if not result['ok']:
        raise _Refused(result['loi'])
    if not result['khong_doi']:
        mark = text[: len(text) - len(before)]
        try:
            # Through the real path: swapping in a file over a link would replace the link.
            _write_atomically(Path(os.path.realpath(path)), mark + result['content'])
        except (OSError, UnicodeError) as exc:
            raise _Refused(f"không ghi được '{name}': {exc}") from None
        _remember_edit(edit_id, before, result['content'])
    return before, result


def sua_file(
    p: Path,
    old: str,
    new: str,
    replace_all: bool = False,
    sid: str = '',
    ten_hien_thi: str = '',
    kin: bool = False,
) -> str:
    """One complete edit on disk, reported in words for the model. Starts with ERROR when nothing
    was changed; never raises. `kin`: the file holds keys, so the report quotes none of its lines."""
    path = Path(p)
    name = ten_hien_thi or path.name
    key = (str(sid), os.path.realpath(path))
    try:
        with _EDIT_LOCK:
            before, result = _edit_file(key, path, old, new, replace_all, name)
    except _Refused as refusal:
        reason = str(refusal)
        if kin:
            # The first line says what is wrong; the lines after it quote the file.
            reason = reason.split('\n', 1)[0].removesuffix(':') + ' ' + _KEPT_CLOSED
        return f'ERROR: {reason}{_count_refusal(key)}'
    with _READS_LOCK:
        _REFUSALS.pop(key, None)
    if result['khong_doi']:
        return f"'{name}' đã có sẵn nội dung này (lần sửa đã áp từ trước), không ghi gì thêm."
    ghi_nhan_ghi(sid, path)
    report = [f"Đã sửa '{name}': {result['so_cho']} chỗ."]
    if kin:
        return f'{report[0]} {_KEPT_CLOSED}'
    note = _KIND_NOTES.get(result['chien_luoc'])
    if note:
        report.append(f'Lưu ý: đây không phải khớp nguyên văn ({note}). Xem lại diff.')
    if result['giua_tu']:
        words = ', '.join(f"'{word}'" for word in result['giua_tu'])
        report.append(f'CHÚ Ý: đoạn vừa thay nằm giữa một từ dài hơn: {words}. Xem lại diff.')
    report.append(diff_ngan(before, result['content'], name).rstrip('\n'))
    return '\n'.join(report) + kiem_loi_moi(path, before, result['content'])
