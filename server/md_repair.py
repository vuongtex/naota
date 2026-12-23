"""Find and heal notes that an old web editor damaged on save: the top info block rewritten
between star or underscore rules ("frontmatter"), backslashes stacked before punctuation
("dau-thoat"). Scanning is a dry run of the repair, so a note is listed exactly when it would change."""
import json
import os
import re
import time
from bisect import bisect_right
from collections import namedtuple
from pathlib import Path

KINDS = ("frontmatter", "dau-thoat")
BOOK = "md_hong_da_soi.json"
MAX_BLOCK_LINES = 2000  # info lines allowed before the second rule
MAX_BYTES = 8 * 1024 * 1024  # heavier files are not notes a person edited
MAX_ITEMS = 500  # damaged files listed by one scan
SKIP_DIRS = {"node_modules", "__pycache__", "site-packages", "venv", "bower_components"}

_MARK = r"(?:[-*+]|\d{1,9}[.)])"
_PREFIX = rf"(?:[ \t]*(?:>[ \t]?|{_MARK}[ \t]+))*"
_FENCE = re.compile(rf"^({_PREFIX})[ \t]*(`{{3,}}|~{{3,}})(.*)$")
_CLOSE = re.compile(r"^([ \t>]*)(`{3,}|~{3,})[ \t]*$")
_LIST = re.compile(rf"^[ \t]*{_MARK}[ \t]")
_BLOCK_START = re.compile(rf"^[ \t]*(?:[>#|]|{_MARK}[ \t])")
# Both start only where a run of backslashes starts: retrying inside a huge run is quadratic.
_DELIM = re.compile(r"(?<!\\)(\\*)(`+|\$\$)")
_STACK = re.compile(r"(?<!\\)(\\{2,})([!#()*+\-.>\[\]_`|~])")
_RULE = re.compile(r"^[ \t]*([*_])(?:[ \t]*\1){2,}$")
# A name: words of letters (combining accents too), digits, "-", "_", joined by spaces or by one
# "." or "/" inside a word (trang.bia, a/b); the old editor may have escaped any of them.
_WORD = r"(?:\\*[-_]|\\?[^\W_]|\\?[\u0300-\u036f])+"
_KEY = re.compile(rf"^[ \t]*{_WORD}(?:(?:[ \t]+|\\*[./]){_WORD})*[ \t]*:")
_DRIVE = r"(?<![^\W_])[A-Za-z]:[\\/]"
# Colons with no space after them that belong to a time, a link, a disk path or "a::b".
_NOT_KEY = re.compile(rf"^[\W\d_]*:|^[^:]*(?:\d:\d|::|://|{_DRIVE})|^[ \t]*mailto:")
# A star counts as a list mark only with real text after it, never when it draws a divider.
_ITEM = re.compile(r"^([ \t]*)\\*(?:-(?=[ \t]|$)|(\*)(?=[ \t].*[^\s*_\\]))(.*)$")
_LEAD = re.compile(r"^[ \t]*(?:\\*[-*+][ \t]+)*")
_APOS = r"(?:(?<![^\W\d_])(?<![\u0300-\u036f])'|'(?![^\W\d_]))"  # not the one in Rock'n'roll
_QUOTED = re.compile(rf"""(?:"(?:[^"\\]|\\.)*(")?|{_APOS}(?:[^']|(?!{_APOS})')*(')?)""")
_SCALAR = re.compile(r"^(?:[!&]\S*[ \t]+)*\\*[|>](?:\\*[-+]|\d)*(?:[ \t]+#.*)?$")  # YAML text block
# Values whose double backslashes are real: search patterns and disk or network paths.
_LITERAL = re.compile(rf"\\\\[^\W_]|(?:^|[\[{{,])[ \t]*\^|{_DRIVE}|\.[*+]|\[\^|\(\?")
# A closing "$" is money after a digit, a space or a short currency sign (US$), else a pattern.
_MONEY = re.compile(r"(?:^|[\d\s])[A-Z]{0,3}\$$")
_CODE_RAW = re.compile(rf"\\[^\W_]|^\\\\+[\[(](?:[ \t]|$)|{_DRIVE}")
_CODE_BARE = re.compile(rf"""["`=;{{}}<$^|/]|{_APOS}|~~~|->|&&|[\w\u0300-\u036f][(\[]|\.[^\W\d_]|(?:^|[ \t])--?[A-Za-z]|^[-*_ \t]{{3,}}$""")

MSG = {  # key: (Vietnamese, English)
    "frontmatter": ("Khối thông tin đầu ghi chú đã biến thành đường kẻ.", "The info block at the top turned into divider lines."),
    "dau-thoat": ("Có dấu \\ thừa đứng trước dấu câu.", "Extra \\ marks sit in front of punctuation."),
    "both": ("Khối thông tin đầu ghi chú thành đường kẻ, lại có dấu \\ thừa trước dấu câu.", "The top info block became divider lines, and extra \\ marks sit before punctuation."),
    "scope": ("Tệp nằm ngoài bộ não đang mở, hoặc không phải ghi chú .md.", "The file is outside the open brain, or is not an .md note."),
    "heavy": ("Tệp quá nặng nên được để yên.", "The file is too large, so it was left alone."),
    "encoding": ("Tệp không đúng bảng mã UTF-8 nên được để yên.", "The file is not UTF-8 text, so it was left alone."),
    "io": ("Không đọc hoặc ghi được tệp, có thể tệp đang bị khoá. Tệp cũ còn nguyên.", "The file could not be read or written; it may be locked. The old file is untouched."),
    "bad_paths": ("Danh sách tệp gửi lên không đọc được.", "The list of files sent could not be read."),
    "no_brain": ("Không tìm thấy bộ não này.", "This brain could not be found."),
}


class _Skip(Exception):
    """A note left alone; the argument is a MSG key."""


def _t(key, pick):
    return pick(*MSG[key]) if pick else MSG[key][0]  # pick(Vietnamese, English) comes from the host


def _wide(line):
    """Indent in columns."""
    line = line.expandtabs(4)
    return len(line) - len(line.lstrip(" "))


def _code_spans(s):
    """Inline code and $$ math spans of one paragraph, paired the CommonMark way."""
    spans, i = [], 0
    while m := _DELIM.search(s, i):
        start, mark, i = m.start(2), m.group(2), m.end()
        if len(m.group(1)) % 2:  # escaped, so the first delimiter character is plain text
            start, mark = start + 1, mark[1:] if mark[0] == "`" else ""
        if mark:
            pattern = r"(?<!`)%s(?!`)" % mark if mark[0] == "`" else r"\$\$"
            if closer := re.compile(pattern).search(s, i):
                spans.append((start, closer.end()))
                i = closer.end()
    return spans


def _drop_stack(m):
    # A backtick keeps its parity, so what is code stays the same after the fix.
    return ("\\" if m.group(2) == "`" and len(m.group(1)) % 2 else "") + m.group(2)


def _fix_inline(s):
    spans = _code_spans(s)
    starts = [a for a, _ in spans]

    def drop(m):
        k = bisect_right(starts, m.start()) - 1
        return m.group(0) if k >= 0 and m.start() < spans[k][1] else _drop_stack(m)

    return _STACK.sub(drop, s)


def _opens_fence(body):
    m = _FENCE.match(body)
    return None if m and m.group(2)[0] == "`" and "`" in m.group(3) else m  # None: inline code


def _reads_as_text(line):
    """False when an indented line carries any sign of code."""
    s = line.strip()
    return not _CODE_RAW.search(s) and not _CODE_BARE.search(s.replace("\\", ""))


def _unstack(text):
    """Drop stacked backslashes everywhere except code and math; the top block is not passed in."""
    lines = text.splitlines(keepends=True)
    out, seg, group_end, code_group = [], [], 0, True
    fence, math, loose, in_list = None, False, True, False
    for n, line in enumerate(lines + [""]):  # the empty last line flushes the last paragraph
        body = line.rstrip("\r\n")
        bare = body.strip()
        wide = _wide(body)
        if fence and (not body.lstrip(" \t").startswith(">") if fence[2] else bool(bare) and wide < fence[3]):
            fence = None  # the quote or list item holding the fence has ended
        code, opener = True, _opens_fence(body)
        if fence:
            end = _CLOSE.match(body)
            fits = end and (fence[2] or (">" not in end.group(1) and len(end.group(1)) <= fence[3] + 3))
            if fits and end.group(2)[0] == fence[0] and len(end.group(2)) >= fence[1]:
                fence = None
        elif math:
            math = "$$" not in body
        elif opener:
            pre = opener.group(1)
            width = len(pre.expandtabs(4)) if pre.strip(" \t>") else 0
            fence, loose = (opener.group(2)[0], len(opener.group(2)), ">" in pre, width), True
        elif bare.lstrip("> \t").startswith("$$") and bare.count("$$") == 1:
            math = loose = True
        elif bare and wide >= 4 and loose and not in_list:  # indented code, unless it all reads as text
            if n >= group_end:
                group_end = next((k for k in range(n, len(lines)) if lines[k].strip() and _wide(lines[k]) < 4), len(lines))
                code_group = not all(_reads_as_text(ln) for ln in lines[n:group_end] if ln.strip())
            code = code_group
        else:
            code, loose = False, not bare
            if _LIST.match(body):
                in_list = True
            elif bare and wide < 2:
                in_list = False
        if code or not bare or _BLOCK_START.match(body):
            out.append(_fix_inline("".join(seg)))
            seg = []
        (out if code or not bare else seg).append(line)
    return "".join(out)


def _is_pair(s):
    """A "name: value" line; with no space after the colon, look-alikes are refused."""
    m = _KEY.match(s)
    return bool(m) and (s[m.end():m.end() + 1] in ("", " ", "\t") or not _NOT_KEY.match(s))


def _find_block(lines):
    """Top block as (first, last, broken by the old editor), or None when there is none."""
    first = next((n for n, ln in enumerate(lines) if ln.strip()), 0)
    top = lines[first].rstrip() if lines else ""
    if top == "---":
        last = next((n for n in range(first + 1, len(lines)) if lines[n].rstrip() in ("---", "...")), 0)
        return (first, last, False) if last else None
    if not _RULE.match(top) or not lines[first].endswith(("\r", "\n")):
        return None
    count, named, sample = 0, False, _wide(top) >= 4
    for n in range(first + 1, len(lines)):
        s = lines[n].rstrip()
        if not s:
            continue
        sample = sample and _wide(s) >= 4  # all of it indented: an example kept as a code block
        if _RULE.match(s):
            return (first, n, True) if count and not sample else None
        item, count = _ITEM.match(s), count + 1
        if count > MAX_BLOCK_LINES or not (named or not item.group(2) if item else _is_pair(s)):
            return None  # a line of prose: these are the owner's own dividers
        named = named or not item
    return None


def _fix_value(s, spans):
    """Drop the stacks of one name or value; spans are its quoted and code parts."""
    if _LITERAL.search(s) or (s.rstrip().endswith("$") and not _MONEY.search(s.rstrip())):
        return s
    return _STACK.sub(lambda m: m.group(0) if any(a <= m.start() < b for a, b in spans) else _drop_stack(m), s)


def _fix_info(lines):
    """Drop stacked backslashes in the lines of the top block, judging each name and value alone."""
    text = "".join(lines)
    across = [(a, b) for a, b in _code_spans(text) if len(text[a:b].splitlines()) > 1]
    out, end, shield, fence = [], 0, None, ""
    for line in lines:
        body = line.rstrip("\r\n")
        start, end = end, end + len(line)
        out.append(line)
        if shield is not None and (not body.strip() or _wide(body) > shield):
            continue  # still inside a text block or an open quote
        shield, opener = None, _opens_fence(body)
        if opener or fence:  # the --- lines may be plain dividers with real code between them
            fence = "" if opener and opener.group(2)[0] == fence else fence or opener.group(2)[0]
            continue
        if any(a < end and start < b for a, b in across) or not (
                _wide(body) < 4 or _ITEM.match(body) or _is_pair(body) or _reads_as_text(body)):
            continue
        lead = _LEAD.match(body).group()
        rest, column = body[len(lead):], len(lead.replace("\\", "").expandtabs(4))
        quotes = list(_QUOTED.finditer(rest))
        is_open = any(not (m[1] or m[2]) for m in quotes)
        spans = [m.span() for m in quotes] + _code_spans(rest)
        colons = [m.end() for m in re.finditer(r":(?=[ \t]|$)", rest) if not any(a <= m.start() < b for a, b in spans)]
        cut = colons[0] if colons else rest.index(":") + 1 if _is_pair(rest) else 0
        name, value = rest[:cut], rest[cut:]
        if is_open or _SCALAR.match(value.strip()):
            shield = column if cut else _wide(body)
        if not is_open:
            value = _fix_value(value, [(a - cut, b - cut) for a, b in spans])
        out[-1] = _STACK.sub(_drop_stack, lead) + _fix_value(name, spans) + value + line[len(body):]
    return out


def _heal_once(text):
    """One pass over a note: (text without stacks, the same text with the top block rebuilt)."""
    lines = text.splitlines(keepends=True)
    first, last, broken = _find_block(lines) or (0, -1, False)
    info, rest = _fix_info(lines[first + 1:last]) if last > 0 else [], _unstack("".join(lines[last + 1:]))
    plain = "".join(lines[:first + 1] + info + [lines[last]]) + rest if last > 0 else rest
    if not broken:
        return plain, plain
    top, kept = lines[first], [_ITEM.sub(r"\1-\3", s) for s in map(str.rstrip, info) if s]
    eol, tail = top[len(top.rstrip("\r\n")):], rest.splitlines(keepends=True)
    while tail and not tail[0].strip():
        tail.pop(0)
    return plain, eol.join(["---", *kept, "---"]) + eol + (eol + "".join(tail) if tail else "")


def repair_text(text):
    """Return (healed text, kinds found). Loops until stable, so a second repair is a no-op."""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    cur, kinds = text[len(bom):], set()
    while True:
        plain, built = _heal_once(cur)
        kinds |= {k for k, hit in zip(KINDS, (built != plain, plain != cur)) if hit}
        if built == cur:
            return bom + cur, [k for k in KINDS if k in kinds]
        cur = built


def atomic_write(path, data):
    """Write through a sibling temp file, so a failed write leaves the old file whole."""
    tmp = Path(f"{path}.{os.getpid()}.{time.monotonic_ns()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


# The host app supplies: brain_dir(name) -> folder; resolve(doc_path) -> real file, raising when
# out of scope; to_doc_path(real file) -> Documents path; state_dir; write_file(path, bytes).
Hooks = namedtuple("Hooks", "brain_dir resolve to_doc_path state_dir write_file", defaults=(atomic_write,))


def _notes(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(files):
            if name.lower().endswith(".md"):
                yield Path(folder, name)


def _load(path):
    if path.stat().st_size > MAX_BYTES:
        raise _Skip("heavy")
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise _Skip("encoding") from None


def _book(state_dir):
    try:
        data = json.loads(Path(state_dir, BOOK).read_text("utf-8"))
    except (OSError, ValueError):  # a missing or broken book means: not scanned yet
        data = None
    return data if isinstance(data, dict) else {}


def _target(hooks, root, doc):
    """Real file of a Documents path: checked by the host, then against the brain folder."""
    try:
        note = Path(hooks.resolve(doc)).resolve()
        if root in note.parents and note.suffix.lower() == ".md" and note.is_file():
            return note
    except Exception:
        pass
    raise _Skip("scope")


def scan(hooks, brain="brain", force=False, pick=None):
    """List damaged notes as (status, payload). Never writes to a note, only the clean mark."""
    root = Path(hooks.brain_dir(brain or "brain")).resolve()
    if not root.is_dir():
        return 400, {"error": _t("no_brain", pick)}
    book = _book(hooks.state_dir)
    seen = book.get(str(root))
    if not force and isinstance(seen, dict) and seen.get("sach") is True:
        return 200, {"items": [], "cham_nguong": False, "bo_qua": "da-soi-sach"}
    items, capped, unread = [], False, False
    for note in _notes(root):
        try:
            kinds = repair_text(_load(note))[1]
            if kinds and len(items) >= MAX_ITEMS:
                capped = True
                break
            if kinds:
                items.append({"path": hooks.to_doc_path(note), "name": note.name, "van_de": kinds,
                              "mo_ta": _t("both" if len(kinds) > 1 else kinds[0], pick)})
        except OSError:
            unread = True  # maybe locked: it could be damaged, so the brain is not called clean
        except Exception:
            pass
    book[str(root)] = {"sach": not items and not unread, "ts": time.time()}
    try:
        atomic_write(Path(hooks.state_dir, BOOK), json.dumps(book).encode("utf-8"))
    except Exception:
        pass  # no mark stored just means the next visit scans again
    return 200, {"items": items, "cham_nguong": capped}


def repair(hooks, brain="brain", paths="", pick=None):
    """Heal the chosen notes (a JSON list of Documents paths), or every note when it is empty."""
    try:
        wanted = json.loads(paths) if (paths or "").strip() else []
        if not isinstance(wanted, list) or not all(isinstance(p, str) for p in wanted):
            raise ValueError(paths)
    except ValueError:
        return 400, {"error": _t("bad_paths", pick)}
    root = Path(hooks.brain_dir(brain or "brain")).resolve()
    if not root.is_dir():
        return 400, {"error": _t("no_brain", pick)}
    chosen, done, failed = bool(wanted), [], []
    for doc in wanted or _notes(root):
        why = None
        try:
            doc = doc if chosen else hooks.to_doc_path(doc)
            note = _target(hooks, root, doc)
            fixed, kinds = repair_text(_load(note))
            if kinds:
                hooks.write_file(note, fixed.encode("utf-8"))
                done.append({"path": doc, "name": note.name, "van_de": kinds})
        except _Skip as skip:
            why = skip.args[0] if chosen else None  # repair-all skips quietly what a scan skips
        except Exception:
            why = "io"
        if why and isinstance(doc, str):
            failed.append({"path": doc, "name": re.split(r"[\\/]", doc)[-1], "loi": _t(why, pick)})
    return 200, {"ok": True, "da_sua": done, "loi": failed}


def make_router(hooks, pick=None):
    """FastAPI routes. Plain def handlers, so FastAPI runs the work in its worker threads."""
    from fastapi import APIRouter, Form
    from fastapi.responses import JSONResponse

    router = APIRouter()

    @router.get("/files/md-hong")
    def list_damaged(brain: str = "brain", force: str = ""):
        status, body = scan(hooks, brain, force.lower() not in ("", "0", "false"), pick)
        return JSONResponse(body, status_code=status)

    @router.post("/files/md-hong/sua")
    def repair_damaged(brain: str = Form("brain"), paths: str = Form("")):
        status, body = repair(hooks, brain, paths, pick)
        return JSONResponse(body, status_code=status)

    return router
