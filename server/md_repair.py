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
_DELIM = re.compile(r"(\\*)(`+|\$\$)")
_STACK = re.compile(r"(\\{2,})([!#()*+\-.>\[\]_`|~])")
_RULE = re.compile(r"^ {0,3}([*_])(?:[ \t]*\1){2,}$")
# A name: words of letters (combining accents too), digits, "-", "_", joined by spaces or by one
# "." or "/" inside a word (trang.bia, a/b); the old editor may have escaped any of them.
_WORD = r"(?:\\?[\w\u0300-\u036f-])+"
_KEY = re.compile(rf"^[ \t]*{_WORD}(?:(?:[ \t]+|\\?[./]){_WORD})*[ \t]*:(?:[ \t].*)?$")
_ITEM = re.compile(r"^([ \t]*)\\*(-(?:[ \t].*)?)$")

MSG = {  # key: (Vietnamese, English)
    "frontmatter": ("Khối thông tin ở đầu ghi chú bị trình sửa cũ đổi thành đường kẻ, nên không phần mềm nào đọc được nữa.", "The old editor turned the info block at the top of this note into divider lines, so no app can read it."),
    "dau-thoat": ("Dấu \\ bị thêm chồng lên trước dấu câu sau mỗi lần lưu bằng trình sửa cũ.", "Backslashes piled up in front of punctuation every time the old editor saved this note."),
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


def _fix_inline(s):
    spans = _code_spans(s)
    starts = [a for a, _ in spans]

    def drop(m):
        k = bisect_right(starts, m.start()) - 1
        if k >= 0 and m.start() < spans[k][1]:
            return m.group(0)
        # A backtick keeps its parity, so what is code stays the same after the fix.
        return ("\\" if m.group(2) == "`" and len(m.group(1)) % 2 else "") + m.group(2)

    return _STACK.sub(drop, s)


def _unstack(text):
    """Drop stacked backslashes everywhere except code, math and a healthy --- block."""
    lines = text.splitlines(keepends=True)
    ends = [k for k, ln in enumerate(lines) if k and ln.rstrip() in ("---", "...")]
    # The old editor always broke the --- block, so an intact one was never saved by it.
    head = ends[0] + 1 if ends and lines[0].rstrip() == "---" else 0
    out, seg = lines[:head], []
    fence, math, loose, in_list = None, False, True, False
    for line in lines[head:] + [""]:  # the empty last line flushes the last paragraph
        body = line.rstrip("\r\n")
        bare = body.strip()
        wide = len(body.expandtabs(4)) - len(body.expandtabs(4).lstrip(" "))
        if fence and (not body.lstrip(" \t").startswith(">") if fence[2] else bool(bare) and wide < fence[3]):
            fence = None  # the quote or list item holding the fence has ended
        code, opener = True, _FENCE.match(body)
        if fence:
            end = _CLOSE.match(body)
            fits = end and (fence[2] or (">" not in end.group(1) and len(end.group(1)) <= fence[3] + 3))
            if fits and end.group(2)[0] == fence[0] and len(end.group(2)) >= fence[1]:
                fence = None
        elif math:
            math = "$$" not in body
        elif opener and not (opener.group(2)[0] == "`" and "`" in opener.group(3)):  # else inline code
            pre = opener.group(1)
            width = len(pre.expandtabs(4)) if pre.strip(" \t>") else 0
            fence, loose = (opener.group(2)[0], len(opener.group(2)), ">" in pre, width), True
        elif bare.lstrip("> \t").startswith("$$") and bare.count("$$") == 1:
            math = loose = True
        elif not (bare and wide >= 4 and loose and not in_list):  # else: indented code block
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


def _fix_block(text):
    """Rebuild the top info block between --- lines; return text as is when unsure."""
    lines = text.splitlines(keepends=True)
    if not lines or not _RULE.match(lines[0].rstrip()):
        return text
    eol, kept = lines[0][len(lines[0].rstrip("\r\n")):], []
    for n, line in enumerate(lines[1:], 1):
        s = line.rstrip()
        item = _ITEM.match(s)
        if _RULE.match(s):
            rest = lines[n + 1:]
            while rest and not rest[0].strip():
                rest.pop(0)
            if not kept or not eol:
                return text
            return eol.join(["---", *kept, "---"]) + eol + (eol + "".join(rest) if rest else "")
        if item:
            kept.append(item.group(1) + item.group(2))
        elif _KEY.match(s):
            kept.append(s)
        elif s or len(kept) > MAX_BLOCK_LINES:
            return text  # a line of prose: these are the owner's own dividers
    return text


def repair_text(text):
    """Return (healed text, kinds found). Loops until stable, so a second repair is a no-op."""
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    cur, kinds = text[len(bom):], set()
    while True:
        plain = _unstack(cur)
        built = _fix_block(plain)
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
                              "mo_ta": " ".join(_t(k, pick) for k in kinds)})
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
