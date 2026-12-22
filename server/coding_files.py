"""File tools for coding with the API engines: paged reads, targeted edits, code search.

Why this module exists
----------------------
The API engines (OpenRouter, OpenAI, Anthropic API, Gemini...) once had only three file tools:
read a whole file, overwrite a whole file, list a folder. Changing ONE line of a 2,000 line file
meant sending all 2,000 lines back: slow, expensive, and code the model was not looking at often
went missing. The CLI engines already edit by "replace this passage with that one", which is why
their edits land precisely, so NAOTA gives the API engines the same kind of tool.

What NAOTA builds on top of that: old_string is matched by a short list of forgiving rules (see
"forgiving match" below), reads come back numbered and errors say what to do next, an edit reports
only the syntax errors it introduced, and a file the model never read cannot be overwritten.

Nothing in here knows about the hub, permissions or safe paths: every path it receives has already
been approved by `mcp_hub._safe_path`. That keeps the module testable against a temp folder, with
no hub to build, and keeps the "what may be touched" decision in one place.

Standard library only.
"""

from __future__ import annotations

import ast, contextlib, difflib, fnmatch, json, os  # noqa: E401
import re, shutil, subprocess, tempfile, threading, time  # noqa: E401
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import winproc  # child processes run without a console window on Windows

Span = Tuple[int, int]

# ----- paged reading -----
# A page holds at most 2000 lines and 50,000 characters. A bigger page would not survive:
# Naota's tool loop trims every result of a Coding session to `engine.CAT_KET_QUA_CODING` (60,000)
# and would cut a longer page in its middle. A 50,000 page arrives whole; the model pages on with
# `offset`.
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
_READS_CAP = 4096  # plenty for a long day of work without growing for ever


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
            f"ERROR: chưa ghi đè '{name}' vì phiên này chưa đọc file đó. "
            'Ghi đè mù là cách nhanh nhất làm mất code người khác vừa viết. '
            'Sửa vài chỗ thì dùng naota_edit_file; thật sự cần viết lại cả file thì '
            'đọc trọn nó bằng naota_read_file trước rồi ghi.'
        )
    if entry.get('mtime') != _modified_ns(target):
        return (
            f"ERROR: chưa ghi đè '{name}' vì file đã đổi kể từ lần phiên này đọc nó "
            '(có thể người dùng vừa sửa tay, hoặc một lệnh vừa ghi vào). '
            'Đọc lại file rồi mới quyết định, hoặc dùng naota_edit_file để chỉ sửa đúng đoạn cần.'
        )
    if int(entry.get('toi') or 0) < int(entry.get('tong') or 0):
        return (
            f"ERROR: chưa ghi đè '{name}' vì phiên này mới đọc tới dòng {entry.get('toi')} "
            f"trên {entry.get('tong')}. "
            'Ghi đè cả file khi chưa thấy hết là xoá mất phần chưa đọc. '
            'Đọc nốt bằng offset, hoặc dùng naota_edit_file.'
        )
    return ''


def giong_output_doc(content: str) -> bool:
    """Is this text naota_read_file output ("N|...") pasted back?"""
    sample = [line for line in str(content or '').split('\n') if line.strip()][:8]
    numbered = sum(1 for line in sample if _NUMBERED_LINE.match(line))
    return len(sample) >= 3 and numbered >= max(3, len(sample) - 1)


def _strip_line_numbers(pasted: str) -> str:
    """Drop the "N|" prefixes when EVERY non-blank line has one (copied straight from a read)."""
    rows = pasted.split('\n')
    filled = [row for row in rows if row.strip()]
    if not filled or not all(_NUMBERED_LINE.match(row) for row in filled):
        return pasted
    return '\n'.join(_NUMBERED_LINE.sub('', row, count=1) if row.strip() else row for row in rows)


# ----- forgiving match for old_string -----
# old_string comes from the model's memory of a read, so it is often right in content and wrong in
# the details a reader skims past: indentation, stray spaces, typographic quotes, a doubly escaped
# newline. NAOTA tries a fixed list of rules, strictest first, and keeps the first rule that finds
# anything. Rules come in four kinds:
#   verbatim   - the text as typed;
#   spacing    - line by line, after evening out blanks;
#   characters - after undoing escapes, outer blanks or typographic characters;
#   likeness   - the closest window by difflib score, never safe enough for replace_all.

# Typographic characters folded to the ASCII a model would type, grouped by what they become.
# Written as escapes because the source file itself must stay free of long dashes.
_FOLDS_BY_TARGET = (
    ('"', '\u201c\u201d'),
    ("'", '\u2018\u2019'),
    ('-', '\u2013\u2212'),
    ('--', '\u2014'),
    ('...', '\u2026'),
    (' ', '\u00a0\u2002\u2003\u2009\u202f\u3000'),
)
_FOLD_TABLE = str.maketrans(
    {char: target for target, sources in _FOLDS_BY_TARGET for char in sources}
)


class _LikenessPolicy:
    """Score bars for the likeness rules, kept together so they read as one decision."""

    # Above this many file lines the likeness rules are skipped: they score every window with
    # SequenceMatcher, which costs file lines times pattern lines.
    max_file_lines = 20_000
    # An anchored block found once only needs a middle that is half alike; when the anchors occur
    # several times the middle must be clearly alike to pick among them.
    single_anchor_bar = 0.50
    shared_anchor_bar = 0.70
    # One line of old_string counts as the same file line from this score up.
    line_bar = 0.80

    @classmethod
    def anchor_bar(cls, candidates: int) -> float:
        return cls.single_anchor_bar if candidates == 1 else cls.shared_anchor_bar


def _fold(text: str) -> str:
    return text.translate(_FOLD_TABLE)


def _score(left: str, right: str) -> float:
    return difflib.SequenceMatcher(None, left, right).ratio()


def _pattern_lines(pattern: str) -> List[str]:
    """old_string as lines, ignoring the empty piece a closing newline leaves behind."""
    pieces = pattern.split('\n')
    return pieces[:-1] if len(pieces) > 1 and pieces[-1] == '' else pieces


class _FileLines:
    """The file split into lines, able to turn a run of lines back into a character span."""

    def __init__(self, text: str):
        self.rows = text.split('\n')
        self._offsets: Optional[List[int]] = None

    def __len__(self) -> int:
        return len(self.rows)

    def span(self, first: int, count: int) -> Span:
        """Characters covered by `count` lines from `first`, leaving out the newline after them."""
        if self._offsets is None:
            offsets, position = [], 0
            for row in self.rows:
                offsets.append(position)
                position += len(row) + 1
            offsets.append(position)
            self._offsets = offsets
        begin = self._offsets[first]
        return begin, max(begin, self._offsets[first + count] - 1)

    def windows(self, width: int, accepts: Callable[[int], bool]) -> List[Span]:
        """Walk the file top down; an accepted window is consumed whole so matches never overlap."""
        found: List[Span] = []
        top = 0
        while top + width <= len(self.rows):
            if accepts(top):
                found.append(self.span(top, width))
                top += width
            else:
                top += 1
        return found


def _exact(content: str, needle: str) -> List[Span]:
    """Every non-overlapping verbatim occurrence, left to right."""
    if not needle:
        return []
    found: List[Span] = []
    cursor = 0
    while True:
        at = content.find(needle, cursor)
        if at < 0:
            return found
        cursor = at + len(needle)
        found.append((at, cursor))


def _lines_equal_after(normalise: Callable[[str], str]):
    """A rule that compares the file and old_string line by line once `normalise` has run on both."""

    def rule(content: str, pattern: str) -> List[Span]:
        lines = _FileLines(content)
        target = [normalise(row) for row in _pattern_lines(pattern)]
        width = len(target)
        if width == 0 or width > len(lines):
            return []
        cleaned = [normalise(row) for row in lines.rows]
        return lines.windows(width, lambda top: cleaned[top : top + width] == target)

    return rule


_trimmed_rule = _lines_equal_after(str.strip)

# Undone in this order, so a literal backslash-n becomes a newline before quotes are touched.
_ESCAPE_UNDO = (('\\n', '\n'), ('\\t', '\t'), ('\\"', '"'), ("\\'", "'"))


def _escape_rule(content: str, pattern: str) -> List[Span]:
    # A doubly escaped old_string arrives as ONE line holding a literal "\n" or "\t". When it has a
    # real newline too, the backslashes are part of the code and must stay as typed.
    has_literal_escape = '\\n' in pattern or '\\t' in pattern
    if '\n' in pattern or not has_literal_escape:
        return []
    unescaped = pattern
    for literal, char in _ESCAPE_UNDO:
        unescaped = unescaped.replace(literal, char)
    return _exact(content, unescaped) or _trimmed_rule(content, unescaped)


def _outer_blank_rule(content: str, pattern: str) -> List[Span]:
    inner = pattern.strip()
    if not inner or inner == pattern:
        return []
    return _exact(content, inner)


_folded_lines_rule = _lines_equal_after(lambda row: _fold(row).strip())


def _typography_rule(content: str, pattern: str) -> List[Span]:
    # Folding can change a length ("..." from one character), so spans are recovered per line
    # rather than from offsets in the folded text. Skip the work when neither side has anything to
    # fold: the earlier rules already saw the same text.
    if _fold(content) == content and _fold(pattern) == pattern:
        return []
    return _folded_lines_rule(content, pattern)


def _anchor_rule(content: str, pattern: str) -> List[Span]:
    """First and last line must match exactly (trimmed); the lines between only need to look alike."""
    lines = _FileLines(content)
    typed = _pattern_lines(pattern)
    width = len(typed)
    if width < 3 or width > len(lines) or len(lines) > _LikenessPolicy.max_file_lines:
        return []
    first, last = typed[0].strip(), typed[-1].strip()
    if not (first and last):
        return []
    typed_body = '\n'.join(row.strip() for row in typed[1:-1])
    scored = []
    rows = lines.rows
    for top in range(len(rows) - width + 1):
        bottom = top + width - 1
        if rows[top].strip() != first or rows[bottom].strip() != last:
            continue
        file_body = '\n'.join(row.strip() for row in rows[top + 1 : bottom])
        scored.append((top, _score(typed_body, file_body)))
    if not scored:
        return []
    bar = _LikenessPolicy.anchor_bar(len(scored))
    return [lines.span(top, width) for top, value in scored if value >= bar]


def _nearby_lines_rule(content: str, pattern: str) -> List[Span]:
    """Every line of the window must be alike its old_string line; a blank typed line fits any."""
    lines = _FileLines(content)
    typed = [row.strip() for row in _pattern_lines(pattern)]
    width = len(typed)
    if width < 2 or width > len(lines) or len(lines) > _LikenessPolicy.max_file_lines:
        return []

    def line_fits(want: str, have: str) -> bool:
        if not want or want == have:
            return True
        return _score(want, have) >= _LikenessPolicy.line_bar

    def accepts(top: int) -> bool:
        window = lines.rows[top : top + width]
        return all(line_fits(want, have.strip()) for want, have in zip(typed, window))

    return lines.windows(width, accepts)


# (name the model and the edit report see, kind, rule). Tried top to bottom.
_MATCH_RULES = (
    ('exact', 'verbatim', _exact),
    ('line_trimmed', 'spacing', _trimmed_rule),
    ('whitespace_normalized', 'spacing', _lines_equal_after(lambda row: ' '.join(row.split()))),
    ('indentation_flexible', 'spacing', _lines_equal_after(str.lstrip)),
    ('escape_normalized', 'characters', _escape_rule),
    ('trimmed_boundary', 'characters', _outer_blank_rule),
    ('unicode_normalized', 'characters', _typography_rule),
    ('block_anchor', 'likeness', _anchor_rule),
    ('context_aware', 'likeness', _nearby_lines_rule),
)
# Rules that pick the most alike text instead of an equal one. Fine for a single edit with a
# reminder to read the diff; refused for replace_all, where one loose bar would land many wrong
# edits at once.
TUONG_TU = {name for name, kind, _rule in _MATCH_RULES if kind == 'likeness'}


def tim_khop(
    content: str, pattern: str, replace_all: bool = False
) -> Tuple[List[Tuple[int, int]], str]:
    """(match spans, strategy name), or ([], '') when no strategy matches."""
    usable = (
        (name, rule) for name, kind, rule in _MATCH_RULES if not (replace_all and kind == 'likeness')
    )
    for name, rule in usable:
        try:
            spans = rule(content, pattern)
        except Exception:
            continue
        if spans:
            return spans, name
    return [], ''


def _indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip())]


def _reindent(replacement: str, old: str, matched: str) -> str:
    """After a line-based fuzzy match the file's indentation may differ from old_string's; shift
    new_string the same way.

    The mapping is learned from the pairs (old_string line, matched file line), which line up since
    both have the same number of lines. If the model typed 2 spaces where the file uses 4 the map
    is {"": "", "  ": "    "} and every new line indented by 2 gets 4. An indent missing from the map
    is scaled when the whole map shares one ratio, and kept as it is otherwise."""
    mapping: Dict[str, str] = {}
    for typed, actual in zip(old.split('\n'), matched.split('\n')):
        if typed.strip() and actual.strip():
            mapping.setdefault(_indent_of(typed), _indent_of(actual))
    if all(typed == actual for typed, actual in mapping.items()):
        return replacement
    ratios = set()
    for typed, actual in mapping.items():
        if typed and not typed.strip(' ') and not actual.strip(' '):
            ratios.add(len(actual) / len(typed))
    ratio = next(iter(ratios)) if len(ratios) == 1 else None
    shifted = []
    for line in replacement.split('\n'):
        indent = _indent_of(line)
        if line.strip():
            if indent in mapping:
                line = mapping[indent] + line[len(indent) :]
            elif ratio and indent and not indent.strip(' '):
                line = ' ' * int(round(len(indent) * ratio)) + line[len(indent) :]
        shifted.append(line)
    return '\n'.join(shifted)


def _line_number_at(content: str, position: int) -> int:
    return content.count('\n', 0, position) + 1


def _nearest_lines(content: str, pattern: str, wanted: int = 3) -> str:
    rows = content.split('\n')
    probe = next((row.strip() for row in _pattern_lines(pattern) if row.strip()), '')
    if not probe or not rows:
        return ''
    stripped = [row.strip() for row in rows]
    close = difflib.get_close_matches(probe, stripped, n=wanted, cutoff=0.5)
    if not close:
        return ''
    used = set()
    hints = []
    for candidate in close:
        index = next(
            (i for i, row in enumerate(stripped) if row == candidate and i not in used), None
        )
        if index is not None:
            used.add(index)
            hints.append(f'  L{index + 1}: {rows[index].strip()[:160]}')
    return 'Dòng gần giống nhất trong file:\n' + '\n'.join(hints)


# Failed edits in a row on one file within one session; at the third the model is told to re-read.
_FAILED_EDITS: Dict[Tuple[str, str], int] = {}


def _count_failure(sid: str, p: Path, failed: bool) -> int:
    key = (str(sid or ''), str(p))
    if not failed:
        _FAILED_EDITS.pop(key, None)
        return 0
    _FAILED_EDITS[key] = _FAILED_EDITS.get(key, 0) + 1
    if len(_FAILED_EDITS) > 2048:
        _FAILED_EDITS.pop(next(iter(_FAILED_EDITS)))
    return _FAILED_EDITS[key]


def _unchanged(content: str) -> dict:
    """Result for an edit that is already in the file: success with nothing to write."""
    return {'ok': True, 'content': content, 'so_cho': 0, 'chien_luoc': '', 'khong_doi': True}


def _refusal(message: str) -> dict:
    return {'ok': False, 'loi': message}


def thay_the(content: str, old: str, new: str, replace_all: bool = False) -> dict:
    """Work out the new content without touching the disk.

    Returns a dict with: ok, content (the new text), so_cho, chien_luoc, loi, khong_doi (the edit
    was already applied)."""
    wanted = _strip_line_numbers(str(old or ''))
    replacement = _strip_line_numbers(str(new or ''))
    if not wanted.strip():
        return _refusal('old_string rỗng. Truyền đúng đoạn chữ đang có trong file cần thay.')
    if wanted == replacement:
        return _refusal(
            'old_string và new_string giống hệt nhau nên không có gì để sửa. '
            'old_string là đoạn đang có, new_string là đoạn muốn thay vào.'
        )
    hits, strategy = tim_khop(content, wanted, replace_all)
    if not hits:
        # The edit landed on an earlier turn and the model sent it again: new_string is already in
        # the file, so call it done.
        if replacement.strip() and replacement in content:
            return _unchanged(content)
        hint = _nearest_lines(content, wanted)
        message = (
            'Không tìm thấy old_string trong file. Kiểm tra lại từng ký tự '
            '(thụt lề, dấu nháy, khoảng trắng), hoặc đọc lại đúng đoạn đó bằng naota_read_file '
            'với offset rồi chép nguyên văn.'
        )
        return _refusal(message + ('\n' + hint if hint else ''))
    # old_string lies inside new_string and new_string already covers every match: the edit was
    # applied before (say, a line added after an existing one). Applying it again would duplicate
    # the added line.
    if strategy == 'exact' and wanted in replacement:
        covering = _exact(content, replacement)
        if covering and all(
            any(outer_start <= start and end <= outer_end for outer_start, outer_end in covering)
            for start, end in hits
        ):
            return _unchanged(content)
    if len(hits) > 1 and not replace_all:
        places = '\n'.join(
            f'  L{_line_number_at(content, start)}: '
            + content[start:end].split('\n')[0].strip()[:120]
            for start, end in hits[:5]
        )
        return _refusal(
            f'old_string khớp {len(hits)} chỗ nên không biết sửa chỗ nào. '
            'Thêm vài dòng xung quanh vào old_string cho nó chỉ khớp một chỗ, '
            f'hoặc truyền replace_all=true nếu muốn sửa tất cả.\n{places}'
        )
    pieces = []
    cursor = 0
    for start, end in hits:
        found = content[start:end]
        pieces.append(content[cursor:start])
        pieces.append(replacement if strategy == 'exact' else _reindent(replacement, wanted, found))
        cursor = end
    pieces.append(content[cursor:])
    return {
        'ok': True,
        'content': ''.join(pieces),
        'so_cho': len(hits),
        'chien_luoc': strategy,
        'khong_doi': False,
    }


def diff_ngan(truoc: str, sau: str, ten: str, tran: int = 4000) -> str:
    lines = difflib.unified_diff(
        truoc.splitlines(True), sau.splitlines(True), fromfile='a/' + ten, tofile='b/' + ten, n=2
    )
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
    command = [rg, '--line-number', '--no-heading', '--color', 'never', '--hidden']
    command += ['--max-filesize', '2M', *excluded]
    if around:
        command += ['-C', str(around)]
    if file_glob:
        command += ['--glob', file_glob]
    return command + ['-e', pattern]


def _tim_rg(
    rg: str, goc: Path, pattern: str, target: str, glob: str, context: int, hien_thi: Path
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
            return _tim_rg(rg, goc, re.escape(pattern), target, glob, context, hien_thi)
        return None
    results = []
    for line in filter(None, (done.stdout or '').splitlines()):
        line = line.removeprefix('./')
        if os.sep == '\\':
            # Only the path part gets forward slashes; the matched text keeps its backslashes.
            path_part, colon, rest = (line, '', '') if target == 'files' else line.partition(':')
            line = path_part.replace('\\', '/') + colon + rest
        results.append(line)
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
) -> str:
    """Search file contents (`content`) or file names (`files`); returns text for the model.

    `hien_thi`: the folder paths are printed relative to (paths the model can reuse with the other
    tools)."""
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

    found: Optional[List[str]] = None
    rg = shutil.which('rg') if dung_rg else None
    if rg and single is None:
        found = _tim_rg(rg, root, query, target, file_glob, context, shown_from)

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
            if target != 'files':
                found.extend(_grep_file(path, rel, regex, context))
            elif _name_matches(rel, query, regex):
                found.append(rel)
            if len(found) >= enough:
                break

    total = len(found)
    page = found[offset : offset + limit]
    if not page:
        if offset == 0:
            return '(không tìm thấy gì)'
        return f'(hết kết quả, chỉ có {total} dòng)'
    text = '\n'.join(row[:400] for row in page)
    if total > offset + limit:
        text += f'\n… [còn kết quả. Xem tiếp: offset={offset + limit}]'
    return text


# ----- one complete edit: read, compute, write, report -----


def _write_atomically(path: Path, text: str) -> None:
    """Write through a temp file next to `path`, keep its permissions, then swap it in."""
    scratch = path.with_name(f'.{path.name}.naota-{os.getpid()}-{int(time.time() * 1000)}.tmp')
    try:
        with open(scratch, 'w', encoding='utf-8', newline='') as sink:
            sink.write(text)
        with contextlib.suppress(OSError):
            os.chmod(scratch, path.stat().st_mode)
        os.replace(scratch, path)
    except OSError:
        with contextlib.suppress(Exception):
            scratch.unlink()
        raise


def sua_file(
    p: Path, old: str, new: str, replace_all: bool = False, sid: str = '', ten_hien_thi: str = ''
) -> str:
    """Apply one edit to `p` (an approved path). Returns text for the model and never raises."""
    path = Path(p)
    label = ten_hien_thi or path.name
    if not path.is_file():
        return (
            f"ERROR: không có file '{label}'. "
            'Tạo file mới thì dùng naota_write_file, naota_edit_file chỉ sửa file đã có.'
        )
    try:
        if path.stat().st_size > 5_000_000:
            return f"ERROR: '{label}' lớn hơn 5 MB, không sửa bằng tool này."
        original = path.read_bytes().decode('utf-8')
    except UnicodeDecodeError:
        return f"ERROR: '{label}' không phải file chữ UTF-8 nên không sửa được bằng tool này."
    except OSError as exc:
        return f"ERROR: không đọc được '{label}': {exc}"
    # Keep the file's line endings: the model always sends "\n", Windows files use "\r\n".
    windows_endings = '\r\n' in original
    working = original.replace('\r\n', '\n') if windows_endings else original
    old_text = str(old or '').replace('\r\n', '\n')
    new_text = str(new or '').replace('\r\n', '\n')
    outcome = thay_the(working, old_text, new_text, bool(replace_all))
    if not outcome['ok']:
        streak = _count_failure(sid, path, True)
        tip = ''
        if streak >= 3:
            tip = (
                '\nĐã hỏng 3 lần liên tiếp trên file này: đọc lại file (naota_read_file) '
                'rồi chép old_string NGUYÊN VĂN từ output đó.'
            )
        return f"ERROR: {outcome['loi']}{tip}"
    _count_failure(sid, path, False)
    if outcome.get('khong_doi'):
        return f"'{label}' đã có sẵn nội dung này (lần sửa đã áp từ trước), không ghi gì thêm."
    updated = outcome['content']
    try:
        _write_atomically(path, updated.replace('\n', '\r\n') if windows_endings else updated)
    except OSError as exc:
        return f"ERROR: không ghi được '{label}': {exc}"
    ghi_nhan_ghi(sid, path)
    strategy = outcome['chien_luoc']
    report = [f"Đã sửa '{label}': {outcome['so_cho']} chỗ."]
    if strategy != 'exact':
        caution = '.'
        if strategy in TUONG_TU:
            caution = (
                ': XEM KỸ diff dưới đây, chỗ được sửa là chỗ GIỐNG NHẤT '
                'chứ không phải chắc chắn đúng chỗ.'
            )
        report.append(f"(Khớp kiểu '{strategy}', không phải khớp nguyên văn{caution})")
    report.append(diff_ngan(working, updated, label))
    report.append(kiem_loi_moi(path, working, updated))
    return '\n'.join(part for part in report if part)
