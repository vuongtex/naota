"""Checks a worktree on this machine before anything goes to GitHub, and reports."""
import os
import re
import shutil
import time

from github_ci_read import suggest_checks, this_system
from github_common import ERROR_CHARS, NAME_CHARS, TAIL_CHARS, WINDOWS, listed, plain_env, run_process
from github_scan import changed_lines, find_secrets, find_shortcuts, parse_diff, read_new_file

BUDGET_S = 600               # imposed: all commands of one round together
BIG_LINES = 400              # imposed
RULE_CHARS = 4000            # imposed
_RULES = ("AGENTS.md", "CLAUDE.md", ".github/CONTRIBUTING.md", "CONTRIBUTING.md")     # written for an AI first
_NO_TOOL = re.compile(
    r"command not found|: not found$|is not recognized as an internal|không được nhận dạng|^make: \S+: (Command not found|No such "
    r"file)|Could not find a production build|ERR_PNPM_NO_\w*NODE|requires a different Python|Unsupported engine|"
    r"npm (ERR!|error) (code (E\w*TIMEDOUT|ENOTFOUND|EAI_AGAIN|ECONN\w+|EBADENGINE)|network)|getaddrinfo (ENOTFOUND|EAI_AGAIN)|"
    r"No module named pytest|Cannot connect to the Docker daemon|error: toolchain|SDK [^\n]*not found|JAVA_HOME", re.I | re.M)
_NO_LIB = re.compile(r"No module named ['\"]?([\w.]+)|Cannot find (?:module|package) ['\"]([^'\"]+)['\"]|"
                     r"Can't resolve ['\"]([^'\"]+)['\"]|package (\S+/\S+) is not in|can't find crate for `(\w+)`")
_REAL_FAIL = re.compile(r"\b[1-9]\d* (failed|failing|failures)\b|AssertionError|SyntaxError|^FAILED |^FAIL\b|✕|✗|error TS\d", re.M)


def cannot_run(code, output, root):
    """True when this machine lacks a tool or library, as opposed to the code being wrong."""
    if _REAL_FAIL.search(output):
        return False
    if code in (126, 127, 9009) or (code == 5 and "no tests ran" in output) or _NO_TOOL.search(output):
        return True
    names = [next(filter(None, found), "") for found in _NO_LIB.findall(output)]
    if not names:
        return False
    for name in names:                           # a missing part of the project itself is a real mistake
        if name.startswith((".", "/", "@/", "~")) or re.match(r"[A-Za-z]:[\\/]", name):
            return False
        top = re.split(r"[./]", name)[0]
        if any(os.path.exists(os.path.join(root, *parts)) for parts in (
                (top,), (top + ".py",), ("src", top), ("src", top + ".py"))):
            return False
    return True


def command_name(item):
    name = str(item.get("name") or "").strip() or str(item.get("run") or "").strip()
    return (name.splitlines() or [""])[0][:NAME_CHARS]


class Checker:
    """git_look runs git so that nothing of the repository runs (GitRunner.inspect)."""

    def __init__(self, git_look, pick, yaml_load, clean_env, system=None, which=shutil.which,
                 clock=time.monotonic, environ=None, budget=BUDGET_S):
        self._git, self._pick, self._yaml, self._clean = git_look, pick, yaml_load, clean_env
        self._system, self._which, self._clock = system or this_system(), which, clock
        self._environ, self._budget = environ, budget

    # KT1
    def rules(self, tree):
        files, parts, room = [], [], RULE_CHARS
        try:
            top, seen = os.path.realpath(tree), set()
            for name in _RULES:
                path = os.path.join(tree, *name.split("/"))
                real = os.path.realpath(path)
                if not os.path.isfile(path) or os.path.commonpath([real, top]) != top:
                    continue                     # a link out of the repository is not its rule
                files.append(path)
                with open(path, "rb") as handle:
                    # a character is 4 bytes at most; one more than fits shows that there is more
                    text = handle.read((RULE_CHARS + 1) * 4).decode("utf-8", "replace").strip()
                if not text or text in seen:
                    continue
                seen.add(text)
                title = f"[{name}]\n"
                block = f"{title}{text}\n"
                if len(block) > room:
                    note = self._pick("[đã cắt, còn nữa trong file]", "[cut here, more in the file]")
                    cut = block[:max(0, room - len(note))]
                    cut = cut[:cut.rfind("\n") + 1]
                    if len(cut) > len(title):
                        parts.append(cut + note)
                    room = 0
                    continue
                parts.append(block)
                room -= len(block)
        except (OSError, ValueError):
            pass
        return {"files": files, "text": "".join(parts).strip()}

    # KT2
    def suggest(self, root):
        return suggest_checks(root, self._yaml, self._system)

    # KT3
    def check(self, tree, base, commands=None):
        report = {"ok": False, "empty": False, "secrets": [], "merge_block": [], "diff_lines": 0, "too_big": False,
                  "checks": [], "failed": [], "skipped": []}
        try:
            files, trouble = self._changes(tree, base)
            if trouble:
                report["failed"] = [self._pick("Không so được với nhánh gốc {b}: ", "Cannot compare with {b}: ")
                                    .replace("{b}", str(base)) + trouble]
                return report
            report["secrets"] = find_secrets(files, self._pick) + self._old_secrets(tree, base, files)
            report["merge_block"] = find_shortcuts(files, self._pick)
            report["diff_lines"] = changed_lines(files)
            report["too_big"] = report["diff_lines"] > BIG_LINES
            report["empty"] = not files
            if files and not report["secrets"]:
                wanted = self.suggest(tree) if commands is None else commands
                report["checks"] = self.run(tree, wanted)
            report["failed"] = [c["name"] for c in report["checks"] if c["status"] == "fail"]
            report["skipped"] = [c["name"] for c in report["checks"] if c["status"] == "skipped"]
            report["ok"] = not report["secrets"] and not report["failed"]
        except Exception as exc:
            report["ok"] = False
            report["failed"] = [self._pick("Kiểm trên máy gặp lỗi: ", "The local check broke: ") + str(exc)[:ERROR_CHARS]]
        return report

    def _look(self, tree, args):
        return self._git(tree, args, check=False)

    def _diff(self, tree, verb, *rest):
        found = self._look(tree, [verb, "-U0", "--text", "-M", "--no-color", "--src-prefix=a/", "--dst-prefix=b/",
                                  "--submodule=short", "--ignore-submodules=dirty", *rest])
        return found, parse_diff(found.out)

    def _changes(self, tree, base):
        """(everything this branch would push, why it could not be told)."""
        start = self._look(tree, ["merge-base", str(base), "HEAD"])
        if start.code or not start.out.strip():
            return [], (start.err.strip().splitlines() or [self._pick("không có điểm chung", "nothing in common")])[-1][:ERROR_CHARS]
        found, files = self._diff(tree, "diff", start.out.strip())
        fresh = self._look(tree, ["ls-files", "--others", "--exclude-standard", "-z"])
        if found.code or fresh.code:
            return [], (found.err or fresh.err).strip()[-ERROR_CHARS:] or "git diff"
        for change in files:                     # a picture is not lines of code
            if any("\0" in text for _n, text in change.added) or any("\0" in t for t in change.removed):
                change.added, change.removed = [], []
        files += [read_new_file(tree, p) for p in fresh.out.split("\0") if p and not p.endswith("/")]
        return files, ""

    def _old_secrets(self, tree, base, files):
        """A key added in one commit and removed in the next would still travel with the branch."""
        found, past = self._diff(tree, "log", "-p", "--no-merges", "--format=", "HEAD", "--not", str(base),
                                 "--remotes=origin", "--")
        if found.code:
            return []
        seen = {(s["path"], s["kind"]) for s in find_secrets(files, self._pick)}
        out = []
        for item in find_secrets(past, self._pick):
            if (item["path"], item["kind"]) not in seen:
                seen.add((item["path"], item["kind"]))
                out.append({**item, "kind": item["kind"] + self._pick(" trong commit cũ", " in an earlier commit")})
        return out

    # commands
    def _argv(self, run):
        if self._system == "windows" and WINDOWS:
            shell = self._which("cmd") or self._which("cmd.exe")
            lines = [ln.strip() for ln in re.sub(r"[\\^]\r?\n", " ", run).splitlines()]
            joined = " && ".join(f"({ln})" for ln in lines if ln and not ln.startswith("#"))
            return f'"{shell}" /d /s /c "{joined}"' if shell else None
        shell = self._which("bash") or self._which("sh")
        return [shell, "-e", "-c", run] if shell else None

    def run(self, tree, commands):
        """Run a list of commands in a folder, nothing compared. Returns the `checks` rows of a report."""
        commands = [c for c in commands if str(c.get("run") or "").strip()]
        env = plain_env(self._clean, self._environ)
        env.update(CI="true", PAGER="cat")
        for name in ("PYTHONPATH", "PYTHONHOME"):        # Naota's own Python must not leak into the project's
            env.pop(name, None)
        end, out, stop = self._clock() + self._budget, [], False
        for item in commands:
            run = str(item["run"])
            row = {"name": command_name(item), "run": run, "status": "skipped", "output": "", "seconds": 0}
            out.append(row)
            argv, begun = self._argv(run), self._clock()
            if stop or not argv or begun >= end:
                row["output"] = self._pick("chưa tới lượt", "not reached") if argv else self._pick(
                    "máy này không có shell", "no shell on this machine")
                continue
            try:
                code, text, _err, late = run_process(argv, tree, env, end - begun, merge=True, tail=TAIL_CHARS * 4)
            except (OSError, ValueError) as exc:
                row["output"] = str(exc)[:ERROR_CHARS]
                continue
            row["seconds"] = self._clock() - begun
            if late:
                text += "\n" + self._pick("[hết giờ, đã dừng lệnh]", "[out of time, the command was stopped]")
            if late or (code and not cannot_run(code, text, tree)):
                row.update(status="fail", output=text[-TAIL_CHARS:])
                stop = True
            elif code:
                row["output"] = text[-TAIL_CHARS:]
            else:
                row.update(status="pass", output=text[-TAIL_CHARS:])
        return out

    # KT4
    def summary(self, report):
        pick, lines = self._pick, []

        def places(items):
            return listed(f"{i['path']}{':' + str(i['line']) if i['line'] else ''} ({i['kind']})" for i in items)
        if report["secrets"]:
            lines.append(pick("Không đẩy vì có khoá bí mật: ", "Not pushed, secrets found: ") + places(report["secrets"]))
        checks = report["checks"]
        if checks:
            good = sum(c["status"] == "pass" for c in checks)
            text = pick("Kiểm trên máy: đạt {a}/{b}", "Local checks: {a}/{b} passed")
            if report["skipped"]:
                text += pick(", bỏ qua {c} (GitHub sẽ kiểm)", ", {c} skipped (GitHub will check)")
            lines.append(text.replace("{a}", str(good)).replace("{b}", str(len(checks)))
                         .replace("{c}", str(len(report["skipped"]))))
        if report["failed"]:
            lines.append(pick("Đỏ: ", "Failing: ") + listed(report["failed"]))
        if report["merge_block"]:
            lines.append(pick("Cần người xem trước khi gộp: ", "Needs a look before merging: ") + places(report["merge_block"]))
        if report["too_big"]:
            lines.append(pick("Thay đổi to ({n} dòng), nên chia nhỏ.", "A large change ({n} lines), better split up.")
                         .replace("{n}", str(report["diff_lines"])))
        return "\n".join(lines)
