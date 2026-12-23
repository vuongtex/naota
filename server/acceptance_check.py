"""The pure checker: clean a list of criteria, and check one file criterion in a folder.

Stands alone on purpose (standard library only, no store, no settings, writes nothing):
other parts load this very file by path and compare its digest to see whether the rules
changed. Without `pick(vi, en)` every sentence is Vietnamese.
"""
import hashlib
import json
import math
import os
import re
import stat
import unicodedata

CRITERIA_MAX = 12
REFS_MAX = 12
LABEL_CHARS = 200
PATH_CHARS = 400
COMMAND_CHARS = 400
PHRASES_MAX, PHRASE_CHARS = 10, 200
KEYS_MAX, KEY_CHARS = 20, 100
ROUNDS_MAX, ROUNDS_DEFAULT = 5, 2

TEXT_BYTES = 2_000_000       # content is read up to here
HASH_BYTES = 1_000_000_000   # a digest is taken up to here
BLOCK_BYTES = 1 << 20
CLOCK_SLACK_S = 2.0          # FAT disks keep file times in steps of two seconds

KINDS = ("command_ok", "file_contains", "file_exists", "json_keys", "owner_confirm")

TEXTS = {
    'empty': (
        'cần ít nhất một tiêu chí',
        'at least one criterion is needed'),
    "not_list": ("{what} phải là một danh sách.", "{what} must be a list."),
    "too_many": ("{what} tối đa {top} mục.", "{what} can hold {top} items at most."),
    "too_long": ("{what} tối đa {top} ký tự.", "{what} can hold {top} characters at most."),
    "not_object": ("Mục {n} không đọc được.", "Item {n} cannot be read."),
    'bad_kind': (
        'Mục {n}: tiêu chí không hợp lệ: {kind}',
        'Item {n}: not a valid criterion: {kind}'),
    "need": ("Mục {n}: thiếu {field}.", "Item {n}: {field} is missing."),
    "not_text": ("{what} phải là chữ.", "{what} must be text."),
    "bad_number": ("{what} phải là một số.", "{what} must be a number."),
    "too_big_number": ("{what} tối đa {top}.", "{what} can be {top} at most."),
    'bad_path': (
        'đường dẫn sản phẩm phải nằm trong bộ não (tương đối, không \'..\'): {path}',
        'the product path must stay inside the brain (relative, no \'..\'): {path}'),
    'bad_target': (
        'Mục {n}: Loại sản phẩm không hợp lệ',
        'Item {n}: Invalid confirmation target'),
    "field.path": ("đường dẫn file", "the file path"),
    "field.command": ("lệnh kiểm", "the check command"),
    "field.content": ("số ký tự ít nhất hay cụm chữ phải có",
                      "a minimum length or a phrase to look for"),
    "field.keys": ("khoá phải có", "the keys to look for"),
    "what.criteria": ("Danh sách tiêu chí", "The list of criteria"),
    "what.outputs": ("Danh sách sản phẩm mong đợi", "The list of expected outputs"),
    "what.sources": ("Danh sách nguồn đầu vào", "The list of sources"),
    "what.label": ("Nhãn", "A label"),
    "what.path": ("Đường dẫn", "A path"),
    "what.command": ("Lệnh kiểm", "The check command"),
    "what.phrases": ("Danh sách cụm chữ", "The list of phrases"),
    "what.phrase": ("Mỗi cụm chữ", "A phrase"),
    "what.keys": ("Danh sách khoá", "The list of keys"),
    "what.key": ("Mỗi khoá", "A key"),
    "what.min": ("Số ký tự ít nhất", "The minimum length"),
    "what.rounds": ("Số vòng sửa", "The number of fix rounds"),
    'missing': (
        'chưa có file {path}',
        'the file {path} is not there yet'),
    'outside': (
        '{path} ngoài bộ não',
        '{path} is outside the brain'),
    'unreadable': (
        'Không đọc được {path}',
        'Cannot read {path}'),
    "no_brain": ("Chưa mở được thư mục của bộ não.", "The brain folder cannot be opened."),
    'changed': (
        'Sản phẩm đã đổi trong lúc kiểm: {path}',
        'Product changed while checking: {path}'),
    'too_big': (
        'file quá lớn để đọc kiểm: {path}',
        'the file is too large to check: {path}'),
    'not_utf8': (
        'không đọc được nội dung dạng chữ: {path}',
        'the content is not readable text: {path}'),
    'older': (
        'file có từ trước khi giao việc, không phải sản phẩm của việc này: {path}',
        'the file is older than the job, not a product of it: {path}'),
    'short': (
        'chỉ có {chars} ký tự, cần {least}',
        'only {chars} characters, needs {least}'),
    'lacks': (
        'thiếu: {items}',
        'missing: {items}'),
    'not_json': (
        'không phải JSON hợp lệ: {path}',
        'not valid JSON: {path}'),
    'not_json_object': (
        'JSON không phải object: {path}',
        'the JSON is not an object: {path}'),
    'confirm': (
        'chờ chủ nhóm xác nhận',
        'waiting for the owner to confirm'),
    "not_here": ("Loại tiêu chí này không kiểm được ở đây.",
                 "This type of criterion cannot be checked here."),
}


def say(pick, key, **values):
    vi, en = TEXTS[key]
    return (pick(vi, en) if pick else vi).format(**values)


class CriteriaError(ValueError):
    """A list of criteria that cannot be accepted; the message says what is wrong."""

    def __init__(self, key, **values):
        self.key, self.values = key, values
        super().__init__(self.text())

    def text(self, pick=None):
        words = {name: say(pick, value) if name in ("what", "field") else value
                 for name, value in self.values.items()}
        return say(pick, self.key, **words)


# ---- cleaning

def _text(value, what, limit, required=None):
    """Trimmed text; too long is refused, never cut. `required` is the error when empty."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise CriteriaError("not_text", what=what)
    value = value.strip()
    if len(value) > limit:
        raise CriteriaError("too_long", what=what, top=limit)
    if not value and required:
        raise required
    return value


def _number(value, what):
    if isinstance(value, (int, float, str)) and not isinstance(value, bool):
        try:
            number = float(value)
            if math.isfinite(number):
                return int(number)
        except (ValueError, OverflowError):
            pass
    raise CriteriaError("bad_number", what=what)


def _words(value, whats, limit, chars):
    """A list of phrases or keys; one plain text counts as a list of one."""
    many, one = whats
    if isinstance(value, str):
        value = [value]
    if not isinstance(value or [], list):
        raise CriteriaError("not_list", what=many)
    kept = []
    for word in value or []:
        if not isinstance(word, str):
            raise CriteriaError("not_text", what=one)
        if len(word) > chars:
            raise CriteriaError("too_long", what=one, top=chars)
        if word.strip():
            kept.append(word)
    if len(kept) > limit:
        raise CriteriaError("too_many", what=many, top=limit)
    return kept


def safe_path(raw):
    """The path as written, once it is sure to stay inside the brain on every system."""
    path = _text(raw, "what.path", PATH_CHARS, CriteriaError("bad_path", path=""))
    parts = path.replace("\\", "/").split("/")
    climbs = any(part.strip(" .") == "" and part not in ("", ".") for part in parts)
    if ("\0" in path or not parts[0] or climbs or re.match(r"[A-Za-z]:", path)
            or all(part in ("", ".") for part in parts)):
        raise CriteriaError("bad_path", path=path.replace("\0", "?")[:80])
    return path


def _items(raw, what, limit):
    if not isinstance(raw, list):
        raise CriteriaError("not_list", what=what)
    if len(raw) > limit:
        raise CriteriaError("too_many", what=what, top=limit)
    for n, item in enumerate(raw, 1):
        if not isinstance(item, dict):
            raise CriteriaError("not_object", n=n)
    return list(enumerate(raw, 1))


def clean_criteria(raw):
    """A checked copy of the criteria. Raises CriteriaError (a ValueError)."""
    if raw is None or raw == []:
        raise CriteriaError("empty")
    return [_criterion(item, n) for n, item in _items(raw, "what.criteria", CRITERIA_MAX)]


def _criterion(item, n):
    kind = item.get("kind")
    if kind not in KINDS:
        raise CriteriaError("bad_kind", n=n, kind=str(kind)[:40])
    clean = {"kind": kind}
    label = _text(item.get("label"), "what.label", LABEL_CHARS)
    if label:
        clean["label"] = label
    if kind == "command_ok":
        clean["command"] = _text(item.get("command"), "what.command", COMMAND_CHARS,
                                 CriteriaError("need", n=n, field="field.command"))
        return clean
    if kind == "owner_confirm" and not item.get("path"):
        if item.get("target") not in (None, "", "message"):
            raise CriteriaError("bad_target", n=n)
        return {**clean, "target": "message"}
    if item.get("path") in (None, ""):
        raise CriteriaError("need", n=n, field="field.path")
    clean["path"] = safe_path(item["path"])
    if kind == "file_contains":
        least = item.get("min_chars")
        least = 0 if least in (None, "") else max(0, _number(least, "what.min"))
        if least > TEXT_BYTES:
            raise CriteriaError("too_big_number", what="what.min", top=TEXT_BYTES)
        phrases = _words(item.get("must_contain"), ("what.phrases", "what.phrase"),
                         PHRASES_MAX, PHRASE_CHARS)
        if not least and not phrases:
            raise CriteriaError("need", n=n, field="field.content")
        clean.update(min_chars=least, must_contain=phrases)
    elif kind == "json_keys":
        clean["keys"] = _words(item.get("keys"), ("what.keys", "what.key"), KEYS_MAX, KEY_CHARS)
        if not clean["keys"]:
            raise CriteriaError("need", n=n, field="field.keys")
    return clean


def clean_refs(raw, what, allow_message=False):
    """Expected outputs or sources: files, and for outputs also the result message."""
    clean = []
    for n, item in _items(raw or [], what, REFS_MAX):
        if allow_message and item.get("target") == "message" and not item.get("path"):
            clean.append({"target": "message"})
            continue
        if item.get("path") in (None, ""):
            raise CriteriaError("need", n=n, field="field.path")
        ref = {"path": safe_path(item["path"])}
        for name in ("sha256", "version", "label"):
            text = _text(item.get(name), "what.label", LABEL_CHARS)
            if text:
                ref[name] = text
        if item.get("required") is False:
            ref["required"] = False
        clean.append(ref)
    return clean


def clean_rounds(raw):
    if raw is None:
        return ROUNDS_DEFAULT
    return min(max(_number(raw, "what.rounds"), 0), ROUNDS_MAX)


# ---- reading files

def locate(root, path):
    """The real place of a brain file, or None when it leads outside."""
    try:
        path = safe_path(path)
    except CriteriaError:
        return None
    top = os.path.realpath(root)
    full = os.path.realpath(os.path.join(top, path.replace("\\", "/")))
    try:
        inside = os.path.commonpath([os.path.normcase(top), os.path.normcase(full)])
    except ValueError:  # another drive
        return None
    return full if inside == os.path.normcase(top) and full != top else None


def inspect(root, path, seen=None):
    """Read a file once: {state, sha256?, size?, mtime?, text?}.

    state: ok, missing, outside, unreadable, no_brain, changed, too_big. The text and the
    digest come from the same read. `seen` remembers results within one check.
    """
    key = path.replace("\\", "/")
    if seen is not None and key in seen:
        return seen[key]
    info = _read(root, path)
    if seen is not None:
        seen[key] = info
    return info


def _read(root, path):
    if not os.path.isdir(root):
        return {"state": "no_brain"}
    full = locate(root, path)
    if full is None:
        return {"state": "outside"}
    try:
        before = os.stat(full)
        facts = {"size": before.st_size, "mtime": before.st_mtime}
        if not stat.S_ISREG(before.st_mode):
            return {"state": "missing"}
        if before.st_size > HASH_BYTES:
            return {"state": "too_big", **facts}
    except (FileNotFoundError, NotADirectoryError):
        return {"state": "missing"}
    except OSError as error:
        return {"state": "unreadable", "error": type(error).__name__}
    digest, kept, count = hashlib.sha256(), [], 0
    try:
        with open(full, "rb", buffering=0) as file:
            before = os.fstat(file.fileno())
            facts = {"size": before.st_size, "mtime": before.st_mtime}
            while True:
                block = file.read(BLOCK_BYTES)
                if not block:
                    break
                digest.update(block)
                count += len(block)
                if before.st_size <= TEXT_BYTES and count <= TEXT_BYTES:
                    kept.append(block)
            after = os.fstat(file.fileno())
    except FileNotFoundError:
        return {"state": "missing"}
    except OSError as error:
        return {"state": "unreadable", "error": type(error).__name__, **facts}
    if (count, after.st_size, after.st_mtime_ns) != (before.st_size, before.st_size,
                                                     before.st_mtime_ns):
        return {"state": "changed", **facts}
    info = {"state": "ok", "sha256": digest.hexdigest(), **facts}
    if count <= TEXT_BYTES:
        info["data"] = b"".join(kept)
    return info


def plain(text):
    """One spelling for accents typed on any system."""
    return unicodedata.normalize("NFC", text)


def fold(text):
    return plain(plain(text).casefold())


# ---- checking

def evidence_of(path, info, born=None):
    found = {"path": path, "exists": info["state"] not in ("missing", "outside", "no_brain")}
    found.update({name: info[name] for name in ("size", "mtime", "sha256", "error")
                  if name in info})
    if info["state"] == "too_big":
        found["too_big"] = True
    if born is not None and "mtime" in info and info["mtime"] < born - CLOCK_SLACK_S:
        found["older_than_job"] = True
    return found


def result(verdict, evidence, pick=None, key=None, **values):
    if key:
        evidence["detail"] = say(pick, key, **values)
    return {"verdict": verdict, "evidence": evidence}


def check_file(root, path, born=None, pick=None, seen=None, look=None):
    """Whether a file is there and is the team's work; `look(info, evidence)` may add to it."""
    info = inspect(root, path, seen)
    evidence = evidence_of(path, info, born)
    state = info["state"]
    if state in ("missing", "outside"):
        return result("fail", evidence, pick, state, path=path)
    if state != "ok":
        return result("unknown", evidence, pick, state, path=path)
    if look:
        verdict = look(info, evidence)
        if verdict:
            return verdict
    if evidence.get("older_than_job"):
        return result("unknown", evidence, pick, "older", path=path)
    return result("pass", evidence)


def check_one(root, criterion, born=None, pick=None, seen=None):
    """Check one criterion about a file: {verdict: pass|fail|unknown, evidence}.

    `born` is when the job was created; without it the age of the file does not matter.
    """
    kind, path = criterion["kind"], criterion.get("path")
    if kind not in ("file_exists", "file_contains", "json_keys", "owner_confirm") or not path:
        return result("unknown", {}, pick, "not_here")

    def text_of(info, evidence):
        if "data" not in info:
            return None, result("unknown", {**evidence, "too_big": True}, pick, "too_big",
                                path=path)
        try:
            return info["data"].decode("utf-8-sig"), None
        except UnicodeDecodeError:
            return None, result("unknown", evidence, pick, "not_utf8", path=path)

    def contains(info, evidence):
        text, problem = text_of(info, evidence)
        if problem:
            return problem
        evidence["chars"] = chars = len(plain(text).strip())
        least = criterion.get("min_chars") or 0
        folded = fold(text)
        lacking = [phrase for phrase in criterion.get("must_contain") or []
                   if fold(phrase) not in folded]
        notes = []
        if chars < least:
            notes.append(say(pick, "short", chars=chars, least=least))
        if lacking:
            notes.append(say(pick, "lacks", items=", ".join(f'"{item}"' for item in lacking)))
        if notes:
            evidence["detail"] = " ".join(notes)
            return result("fail", evidence)
        return None

    def has_keys(info, evidence):
        text, problem = text_of(info, evidence)
        if problem:
            return problem
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            return result("fail", evidence, pick, "not_json", path=path)
        if not isinstance(data, dict):
            return result("fail", evidence, pick, "not_json_object", path=path)
        have = {plain(key) for key in data}
        lacking = [key for key in criterion.get("keys") or [] if plain(key) not in have]
        return result("fail", evidence, pick, "lacks",
                      items=", ".join(lacking)) if lacking else None

    def confirm(info, evidence):
        return result("unknown", evidence, pick, "confirm")

    look = {"file_contains": contains, "json_keys": has_keys, "owner_confirm": confirm}.get(kind)
    return check_file(root, path, born, pick, seen, look)
