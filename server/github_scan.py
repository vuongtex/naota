"""Looks through what a branch is about to push: secrets, tests made easier, size."""
import os
import re
from collections import Counter

FILE_BYTES = 100 * 1024 * 1024     # GitHub takes no larger file, so no key can leave in the part not read
HEAD_BYTES = 8000            # git too calls a file binary by a zero byte in this much
# Every length is that of the real keys, so a key cut short is none; one line for each in quyet-dinh.md. A prefix of plain
# letters also turns up inside base64: there the length is exact. The others may grow.
SECRETS = (
    ("AWS", r"(?<![A-Z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}(?![A-Z0-9])"),
    ("GitHub", r"(?<![A-Za-z0-9])(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{82})"),
    ("Google", r"(?<![A-Za-z0-9])(?:AIza[0-9A-Za-z_-]{35}(?![A-Za-z0-9_-])|GOCSPX-[0-9A-Za-z_-]{28})"),
    ("Groq", r"(?<![A-Za-z0-9])gsk_[A-Za-z0-9]{52}"),
    ("xAI", r"(?<![A-Za-z0-9])xai-[A-Za-z0-9]{80}"),
    # a digit tells a key from `sk-xxxx` in a manual and from most class names
    ("sk-", r"(?<![A-Za-z0-9_-])sk-(?:(?=[A-Za-z]*\d)[A-Za-z0-9]{32}|or-v1-(?=[A-Za-z]*\d)[A-Za-z0-9]{64}|"
            r"(?!or-)[a-z]+-(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{65})"),
    ("Stripe", r"(?<![A-Za-z0-9])[rs]k_live_[A-Za-z0-9]{24}"),
    ("Slack", r"(?<![A-Za-z0-9])xox[abeoprs]-(?:\d+-)+\d*[A-Za-z]|hooks\.slack\.com/services/T\w+/B\w+/[A-Za-z0-9]{24}"),
    # `bot` as in the address api.telegram.org/bot<key>/; a capital tells it from the names after an account number
    ("Telegram", r"(?<![A-Za-z0-9])(?:bot)?\d{6,16}:(?=[a-z0-9_-]*[A-Z])[A-Za-z0-9_-]{34}"),
    ("PEM", r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"))
_ANY_SECRET = re.compile("|".join(f"({p})" for _n, p in SECRETS))
_SECRET_FILE = re.compile(
    r"\.env(rc|~|[._-].*)?|env\.(local|dev|development|prod|production|staging|secrets?)|id_(rsa|dsa|ecdsa|ed25519)|"
    r"(.*[._-])?credentials\.json|service[._-]?account.*\.json|client_secret.*\.json|\.netrc|\.pypirc|\.git-credentials|"
    r"\.htpasswd|.*\.(p12|pem|pfx|key|jks|keystore|ppk)", re.I)
_SAMPLE = re.compile(r"(^|[._-])(dist|example|sample|template)([._-]|$)", re.I)
_GENERATED = re.compile(
    r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|Cargo\.lock|composer\.lock|"
    r"Gemfile\.lock|go\.sum|flake\.lock|Pipfile\.lock|poetry\.lock|uv\.lock)$|\.min\.(js|css)$|(^|/)(build|dist|vendor|"
    r"node_modules)/|\.snap$|_pb2(_grpc)?\.pyi?$|\.generated\.", re.I)
_CI_FILE = re.compile(r"^(\.github/(workflows|actions)/|\.circleci/|\.gitlab-ci\.yml$|azure-pipelines\.yml$|Jenkinsfile$)")
_TEST_FILE = re.compile(r"(^|/)(tests?|__tests__|specs?)/.*\.\w+$|(^|/)test_[^/]*\.\w+$|[._-](test|spec)s?\.\w+$|"
                        r"Tests?\.(java|kt|cs)$", re.I)
_CODE = re.compile(r"\.(py|[cm]?[jt]sx?|go|java|kt|rs|rb|php|cs|vue|svelte)$", re.I)
_JS = r"\.([cm]?[jt]sx?|vue|svelte)$"
# (files, one test, a mark that skips or singles out)
_LANGS = tuple((re.compile(f, re.I), re.compile(t), re.compile(s)) for f, t, s in (
    (r"\.py$", r"^\s*(async\s+)?def\s+test\w*\s*\(",
     r"pytest\.mark\.(skip|skipif|xfail)\b|\bpytest\.(skip|xfail)\s*\(|\bunittest\.(skip\w*|expectedFailure)\b|"
     r"^\s*@(skip|skipIf|skipUnless|expectedFailure)\b|\.skipTest\s*\(|\braise\s+(unittest\.)?SkipTest\b"),
    (_JS, r"^\s*(it|test)(\.\w+)*\s*(\(|`)",
     r"\b(it|test|describe|context|suite)(\.\w+)*\.(skip|only|todo|fixme|skipIf|runIf)\b|(?<![.\w])(xit|xtest|xdescribe|fit|"
     r"fdescribe)\s*\("),
    (r"_test\.go$", r"^func\s+(Test|Fuzz|Example)\w*\s*\(", r"\b[tbf]\.(Skip|SkipNow|Skipf)\s*\("),
    (r"\.(java|kt)$", r"^\s*@(Test|ParameterizedTest|RepeatedTest)\b", r"@(Disabled\w*|Ignore)\b"),
    (r"\.rs$", r"^\s*#\[(\w+::)*test\b", r"#\[ignore\b"),
    (r"\.(rb|php|cs)$", r"^\s*(it\s+['\"]|(public\s+)?function\s+test|\[(Fact|Theory|Test)\b)",
     r"^\s*(xit|fit|pending)\b|markTestSkipped|\[Ignore\b")))
_LINT_OFF = re.compile(
    r"/\*\s*eslint-disable(?!-)|^#.*\b(flake8|ruff)\s*[:=]\s*noqa|^#\s*pylint\s*:\s*(skip-file|disable)|@ts-nocheck|"
    r"^#\s*type\s*:\s*ignore|^#\s*mypy\s*:\s*(ignore|disable)|^#\s*pyright\s*:\s*(ignore|basic|report\w+\s*=\s*false)")
_COVER = re.compile(r"fail[_-]under|coverage_?threshold|check-coverage|minimum_coverage|--threshold|jacoco\w*minimum", re.I)
_COVER_FILE = re.compile(r"(^|/)(\.coveragerc|\.?codecov\.ya?ml|\.nycrc[^/]*)$", re.I)
_COVER_KEY = re.compile(r"[\"']?(branches|functions|lines|statements)[\"']?\s*:\s*\d")
_COVER_HOME = re.compile(r"(^|/)(package\.json|(jest|vitest|vite)\.config\.\w+)$", re.I)
_HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def is_generated(path):
    return bool(_GENERATED.search(path))


def is_secret_file(path):
    name = path.rsplit("/", 1)[-1]
    return bool(_SECRET_FILE.fullmatch(name)) and not _SAMPLE.search(name)


def secret_kind(line):
    found = _ANY_SECRET.search(line)
    return SECRETS[found.lastindex - 1][0] if found else ""


def _unquote(path):
    """Git quotes only names with tabs, quotes or newlines (core.quotePath is off)."""
    path = path.rstrip("\t")
    if not path.startswith('"'):
        return path
    raw = re.sub(rb"\\([0-7]{3}|.)", lambda m: (bytes([int(m.group(1), 8)]) if len(m.group(1)) == 3 else {
        b"t": b"\t", b"n": b"\n", b"r": b"\r"}.get(m.group(1), m.group(1))), path[1:-1].encode())
    return raw.decode("utf-8", "replace")


class FileChange:
    """One changed file: added holds (line number, text), removed holds texts."""

    def __init__(self, path, status="changed"):
        self.path, self.status, self.added, self.removed = path, status, [], []


def parse_diff(text):
    """`git diff -U0` as FileChange rows. Hunks are counted, so content that looks like a header is content."""
    files, now, old_left, new_left, line_no = [], None, 0, 0, 0
    for line in text.split("\n"):
        if old_left > 0 or new_left > 0:
            mark = line[:1]
            if mark == "+":
                now.added.append((line_no, line[1:]))
                line_no, new_left = line_no + 1, new_left - 1
                continue
            if mark == "-":
                now.removed.append(line[1:])
                old_left -= 1
                continue
            if mark == " ":
                line_no, old_left, new_left = line_no + 1, old_left - 1, new_left - 1
                continue
            if mark == "\\":
                continue
            old_left = new_left = 0
        if line.startswith("diff --git "):
            now = FileChange("")
            files.append(now)
            half = line[11:]                     # both halves are equal unless a rename says so below
            now.path = _unquote('"' + half.split(' "b/', 1)[1]) if ' "b/' in half else half[len(half) // 2 + 1:][2:]
        elif now is None:
            continue
        elif line.startswith("@@ "):
            found = _HUNK.match(line)
            if found:
                old_left, new_left = int(found.group(1) or 1), int(found.group(3) or 1)
                line_no = int(found.group(2))
        elif line.startswith("new file mode"):
            now.status = "added"
        elif line.startswith("deleted file mode"):
            now.status = "deleted"
        elif line.startswith("rename to "):
            now.status, now.path = "renamed", _unquote(line[10:])
        elif line.startswith("+++ ") and line[4:].rstrip("\t") != "/dev/null":
            name = _unquote(line[4:])
            now.path = name[2:] if name.startswith("b/") else name
    return files


def read_new_file(root, path):
    """A file git does not know yet. A link is its target's name, as git would store it."""
    change = FileChange(path, "added")
    full = os.path.join(root, *path.split("/"))
    try:
        if os.path.islink(full):
            change.added = [(1, os.readlink(full))]
            return change
        with open(full, "rb") as handle:
            if b"\0" in handle.read(HEAD_BYTES):
                return change
            handle.seek(0)
            left = FILE_BYTES
            while left > 0 and (line := handle.readline(left)):
                left -= len(line)
                change.added.append((len(change.added) + 1, line.decode("utf-8", "replace").rstrip("\n")))
    except OSError:
        pass
    return change


def find_secrets(files, pick):
    """One finding per line, never with the value."""
    out = []
    for change in files:
        if change.status in ("added", "renamed") and is_secret_file(change.path):
            out.append({"path": change.path, "line": 0, "kind": pick("file khoá bí mật", "secret file")})
            continue
        for line_no, line in change.added:
            kind = secret_kind(line)
            if kind:
                out.append({"path": change.path, "line": line_no, "kind": pick("khoá ", "key ") + kind})
    return out


def find_shortcuts(files, pick):
    """Changes that could make checks pass without the code being right: a person looks before the merge."""
    out, tests, shrunk, gone = [], 0, [], []
    removed = Counter(line.strip() for c in files for line in c.removed)

    def flag(change, line, vi, en):
        item = {"path": change.path, "line": line, "kind": pick(vi, en)}
        if item not in out:
            out.append(item)
    for change in files:
        if _CI_FILE.search(change.path):
            flag(change, 0, "sửa file CI", "CI file changed")
        if is_generated(change.path):
            continue
        lang = next((x for x in _LANGS if x[0].search(change.path)), None)
        balance = 0
        if lang:
            balance = sum(bool(lang[1].search(t)) for _n, t in change.added) - sum(bool(lang[1].search(t)) for t in change.removed)
        tests += balance
        if change.status == "deleted" and _TEST_FILE.search(change.path) and _CODE.search(change.path):
            gone.append((change, balance))
        elif balance < 0:
            shrunk.append(change)
        cover = _COVER_FILE.search(change.path)
        limits = _COVER_HOME.search(change.path)
        for line_no, line in change.added:
            text = line.strip()
            if not text:
                continue
            is_mark = lang and lang[2].search(line)
            is_off = _LINT_OFF.search(line) and _CODE.search(change.path)
            if (is_mark or is_off) and removed[text] > 0:
                removed[text] -= 1               # the same mark was there before: moved, not new
            elif is_mark:
                flag(change, line_no, "bỏ qua hoặc chỉ chạy một bài kiểm", "test skipped or singled out")
            elif is_off:
                flag(change, line_no, "tắt kiểm lỗi cho cả file", "lint switched off for the file")
        lines = [*(t for _n, t in change.added), *change.removed]
        if change.status != "added" and any(_COVER.search(t) or cover or (limits and _COVER_KEY.search(t)) for t in lines):
            flag(change, 0, "đổi mức phủ kiểm thử", "coverage limit changed")
    for change in shrunk if tests < 0 else []:
        flag(change, 0, "bớt bài kiểm", "fewer tests")
    for change, balance in gone:
        if tests < 0 or not balance:             # tests that moved elsewhere are not lost
            flag(change, 0, "xoá file kiểm", "test file deleted")
    return out


def changed_lines(files):
    return sum(len(c.added) + len(c.removed) for c in files if not is_generated(c.path))
