"""Texts of the job runner: task, branch name, pull request, reasons, lessons. No side effects but the lesson file."""
import os
import re
import unicodedata

from github_common import MARK, NAME_CHARS, write_atomic

TASK_CHARS, TITLE_CHARS, NEXT_CHARS = 1500, 120, 4000        # imposed
LESSONS, LESSON_CHARS = 30, 300                              # imposed
SLUG_CHARS = 36       # room for the first six words of a task: what, of what, where (thu_con_so.py)
BODY_CHARS = 65_536   # GitHub takes no longer text for a pull request
CLIP = "\U0001F4CE"   # the paper clip in front of an attached file


def clean_task(text):
    """What the person wrote, without the blocks the app puts in front of a message."""
    text = str(text or "").strip()
    if text.startswith(MARK):
        return ""
    while text:
        if text.startswith(CLIP):
            text = text.partition("\n")[2].lstrip()
            continue
        if not text.startswith("["):
            break
        depth, end = 0, -1
        for index, char in enumerate(text):
            depth += (char == "[") - (char == "]")
            if not depth:
                end = index
                break
        if end < 0 or text[end + 1:end + 2] == "(":          # never closed, or a link the person typed
            break
        text = text[end + 1:].lstrip()
    return text.strip()


def title_of(task):
    line = next((ln.strip() for ln in task.splitlines() if ln.strip()), "")
    return line if len(line) <= TITLE_CHARS else line[:TITLE_CHARS - 3].rstrip() + "..."


def slug_of(title):
    plain = unicodedata.normalize("NFD", title.replace("đ", "d").replace("Đ", "D"))
    words = re.findall(r"[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c)).lower())
    out = ""
    for word in words:
        if out and len(out) + len(word) + 1 > SLUG_CHARS:
            break
        out = f"{out}-{word}" if out else word[:SLUG_CHARS]
    return out or "viec"


def pull_body(task, report, engine, model):
    """Read on GitHub by anyone, hence English."""
    checks = [f"- {c['name']}: {'passed' if c['status'] == 'pass' else c['status']}" for c in report.get("checks") or []]
    parts = ["## What", task[:TASK_CHARS] or "-", "## Checks on the owner's machine", "\n".join(checks) or "- none"]
    if report.get("merge_block"):
        parts += ["## Needs a look before merging",
                  "\n".join(f"- `{b.get('path')}`: {b.get('kind')}" for b in report["merge_block"])[:BODY_CHARS // 2]]
    if report.get("too_big"):
        parts += ["## Size", f"{report.get('diff_lines')} changed lines: consider splitting it."]
    parts.append("---\nMade by Naota" + (f" with {engine}" if engine else "") + (f" ({model})" if model else "") + ".")
    return "\n\n".join(parts)


def push_failure(err, code=""):
    """auth, perm, diverged or other."""
    if code in ("auth", "bad_token"):
        return "auth"
    if code:
        return "other"
    if re.search(r"non-fast-forward|fetch first|stale info|\(would clobber|cannot lock ref", err):
        return "diverged"
    if re.search(r"error: 403|Permission to \S+ denied|not granted|protected branch|GH006|GH013|refusing to allow|"
                 r"Repository not found|error: 404", err, re.I):
        return "perm"
    if re.search(r"Authentication failed|could not read (Username|Password)|Invalid username|error: 401|terminal prompts",
                 err, re.I):
        return "auth"
    return "other"


def push_reason(kind, err, pick, guard=""):
    if guard:
        return guard
    if kind == "auth":
        return pick("Chưa đăng nhập GitHub hoặc phiên đã hết hạn. Vào trang Kết nối dữ liệu nối lại, Naota sẽ tự đẩy tiếp.",
                    "GitHub is signed out or the session expired. Reconnect on Data connections and Naota pushes again.")
    if kind == "perm":
        if "workflow" in err:
            return pick("Tài khoản GitHub thiếu quyền Workflows nên không đẩy được file CI. Cấp thêm quyền rồi bấm Đẩy lần nữa.",
                        "The GitHub account lacks the Workflows permission, needed for CI files. Grant it, then press Push once more.")
        return pick("Tài khoản GitHub không có quyền ghi vào kho này. Nhờ chủ kho cấp quyền ghi, hoặc nối tài khoản khác.",
                    "The GitHub account may not write to this repository. Ask its owner for write access or connect another.")
    if kind == "diverged":
        return pick("Nhánh trên GitHub có commit mà máy này không có. Bảo Naota gộp phần đó vào, hết lượt Naota tự đẩy.",
                    "The branch on GitHub has commits this machine lacks. Tell Naota to merge them in; it pushes after that turn.")
    if re.search(r"Could not resolve|Failed to connect|timed out|Connection|unable to access|took too long|quá lâu", err, re.I):
        return pick("Không gọi được GitHub, có thể do mạng. Naota sẽ tự thử lại.",
                    "GitHub could not be reached, probably the network. Naota retries by itself.")
    return pick("GitHub không nhận lần đẩy này. Naota sẽ tự thử lại; vẫn hỏng thì xem quyền và luật của kho trên GitHub.",
                "GitHub did not take this push. Naota retries; if it keeps failing, check the repository's rules on GitHub.")


def fixed_lesson(what, line, files, pick):
    """One line of at most LESSON_CHARS: a name each for what failed and where it was mended, the rest for the error."""
    where = ""
    for name in files:
        if len(where) + len(name) + 2 > NAME_CHARS:
            break
        where += (", " if where else "") + name
    end = pick(". Đã sửa ở ", ". Fixed in ") + where if where else "."
    start = what[:NAME_CHARS] + pick(" từng đỏ: ", " failed once: ")
    return start + line[:LESSON_CHARS - len(start) - len(end)] + end


def lesson_path(brain_dir, name):
    return os.path.join(brain_dir, "Naota", "learned", "repos", name.replace("/", "__") + ".md")


def read_lessons(path):
    """TL10: old first. Lines the owner wrote count like ours."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return [ln.strip()[2:].strip()[:LESSON_CHARS] for ln in handle if ln.strip().startswith("- ")][-LESSONS:]
    except OSError:
        return []


def add_lesson(path, text):
    text = " ".join(text.split())[:LESSON_CHARS].strip()
    kept = read_lessons(path)
    if not text or text in kept:
        return
    other = []
    try:                                         # a heading or a note the owner added stays on top
        with open(path, encoding="utf-8", errors="replace") as handle:
            other = [ln.rstrip("\n") for ln in handle if not ln.strip().startswith("- ")]
    except OSError:
        pass
    head = "\n".join(other).strip()
    write_atomic(path, (head + "\n\n" if head else "") + "\n".join("- " + ln for ln in [*kept, text][-LESSONS:]) + "\n")
