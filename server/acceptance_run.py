"""Check a whole contract: every criterion, expected output and source, plus commands.

Reads and runs, never writes. Called outside every lock, because a command or a large
file can take minutes.
"""
import hashlib
import json
import os
import re

import acceptance_check as check
from team_texts import say

COMMAND_S = 120
OUTPUT_CHARS = 600
TIMEOUT_EXIT = 124
UNAVAILABLE = "unavailable"
WORD = re.compile(r'"([^"]*)"|\'([^\']*)\'|(\S+)')
SCRIPT_ENDINGS = (".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".ps1", ".bat", ".cmd", ".rb",
                  ".php", ".pl")
# What only starts something else: the word after it is what really runs.
LAUNCHERS = {"python", "pythonw", "py", "pypy", "node", "deno", "bun", "tsx", "ts-node", "sh",
             "bash", "zsh", "dash", "ksh", "powershell", "pwsh", "cmd", "ruby", "php", "perl",
             "uv", "uvx", "npx", "poetry", "pipenv", "run", "coverage", "pdb", "runpy", "env",
             "time", "timeout", "nice", "nohup", "sudo", "exec", "call", "source", "."}
# Options followed by a value, which is not the program.
VALUED = {"-X", "-W", "-r", "--require", "--import", "-ExecutionPolicy"}
# Options that make a launcher read a file, or take the program from the line itself.
NOT_RUN = {"python": ("-c",), "py": ("-c",), "node": ("-c", "--check", "-e", "--eval", "-p"),
           "sh": ("-n",), "bash": ("-n",), "php": ("-l", "-r"), "ruby": ("-c", "-e"),
           "perl": ("-c", "-e")}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True)
                          .encode("utf-8", "surrogatepass")).hexdigest()


def text_digest(text):
    return hashlib.sha256(str(text or "").encode("utf-8", "surrogatepass")).hexdigest()


# ---- commands

def run_command(runner, root, command):
    """Run a check command: {ran, exit, output, error}. Never raises."""
    if runner is None:
        return {"ran": False, "exit": None, "output": "", "error": "no runner"}
    try:
        got = runner(str(root), command, COMMAND_S)
        late = bool(got.get("timed_out"))
        code = TIMEOUT_EXIT if late else got.get("exit")
        return {"ran": isinstance(code, int), "exit": code,
                "output": str(got.get("output") or "")[-OUTPUT_CHARS:],
                "error": str(got.get("error") or "")[-OUTPUT_CHARS:]}
    except Exception as error:
        return {"ran": False, "exit": None, "output": "",
                "error": f"{type(error).__name__}: {error}"[-OUTPUT_CHARS:]}


def split_words(command):
    """The words of a command, unquoted and without the separators after them."""
    return [(a or b or c).rstrip(";&|)") for a, b, c in WORD.findall(command)]


def program_words(command):
    """Positions, among split_words, of what the command runs rather than hands over."""
    words, found, name, looking, value = split_words(command), set(), "", True, False
    for n, (match, word) in enumerate(zip(WORD.finditer(command), words)):
        if value:
            value = False
        elif looking and word:
            if word in NOT_RUN.get(name, ()):
                looking = False
            elif word in VALUED:
                value = True
            elif not re.match(r"-|<$|/\w$|\w+=|\d+[smh]?$", word):
                found.add(n)
                name = re.split(r"[/\\]", word.lstrip("("))[-1].lower()
                name = re.sub(r"(\.exe|\.cmd)$", "", name)
                name = re.sub(r"[\d.]+$", "", name) or name
                looking = name in LAUNCHERS
        if match[3] and match[3][-1] in ";&|":  # another command starts
            name, looking, value = "", True, False
    return found


def mentioned(root, command, only=None):
    """The brain files a command names, in order; `only` limits it to some positions."""
    words, found = split_words(command), []
    for n, word in enumerate(words):
        if only is not None and n not in only:
            continue
        names = [word.replace("\\", "/")]
        if n and words[n - 1] == "-m":
            names = [word.replace(".", "/") + ".py", word.replace(".", "/") + "/__main__.py"]
        for name in names:
            if os.path.isabs(name):
                try:
                    name = os.path.relpath(os.path.realpath(name),
                                           os.path.realpath(root)).replace("\\", "/")
                except ValueError:
                    continue
            full = check.locate(root, name) if name else None
            if full and os.path.isfile(full):
                found.append(name)
    return found


def find_script(root, command):
    """The brain file a command runs, however its path is written; None when there is none."""
    found = mentioned(root, command)
    scripts = [name for name in found if name.lower().endswith(SCRIPT_ENDINGS)]
    return (scripts or found or [None])[0]


def sha_of(root, path):
    return check.inspect(root, path).get("sha256") or UNAVAILABLE


def script_state(root, command):
    """(path or "", digest or "unavailable") of the file a command runs."""
    path = find_script(root, command)
    return path or "", sha_of(root, path) if path else UNAVAILABLE


def checker_state(root, command, pinned):
    """(path, digest, whether it is the check script the criteria were set with).

    A file that the command only names, and that was not there when the criteria were set,
    is the product to come: it has no say here. A program that came later does.
    """
    path, sha = script_state(root, command)
    if not pinned or pinned == sha:
        return path, sha, True
    programs = mentioned(root, command, program_words(command))
    same = [name for name in programs or mentioned(root, command)
            if sha_of(root, name) == pinned]
    if programs and len(same) == len(programs) or not programs and same:
        return same[0], pinned, True
    if not programs and pinned == UNAVAILABLE:
        return "", UNAVAILABLE, True
    return path, sha, False


def check_command(root, criterion, isolate, runner, pick):
    command = criterion["command"]
    evidence = {"command": command}

    def answer(verdict, key=None, **values):
        if key:
            evidence["detail"] = say(pick, key, **values)
        return {"verdict": verdict, "evidence": evidence}

    pinned = criterion.get("checker_sha256")
    path, sha, trusted = state = checker_state(root, command, pinned)
    if path:
        evidence["script"] = path
    evidence["script_sha256"] = sha
    if isolate or criterion.get("requires_isolated_checker"):
        evidence["reason"] = "checker_isolation_unavailable"
        return answer("unknown", "check.isolation")
    if not trusted:
        return answer("unknown", "check.script_changed", path=path or command)
    ran = run_command(runner, root, command)
    evidence.update({name: ran[name] for name in ("exit", "output", "error")
                     if ran[name] not in (None, "")})
    if not ran["ran"]:
        return answer("unknown", "check.not_run")
    if checker_state(root, command, pinned) != state:
        return answer("unknown", "check.script_changed", path=path or command)
    if ran["exit"] == TIMEOUT_EXIT:
        return answer("fail", "check.timeout")
    return answer("pass") if ran["exit"] == 0 else answer("fail", "check.exit", code=ran["exit"])


# ---- the state of the product

def file_entry(root, path):
    """What a file is now. Without a digest, size and time stand in for the content."""
    info = check.inspect(root, path)
    entry = {"target": "file", "path": path, "sha256": info.get("sha256", "")}
    if info["state"] in ("missing", "outside"):
        entry["missing"] = True
    elif not entry["sha256"]:
        entry.update({name: info[name] for name in ("size", "mtime") if name in info})
    return entry


def same_entry(old, new):
    if old.get("sha256"):
        return old["sha256"] == new.get("sha256")
    if old.get("missing"):
        return bool(new.get("missing"))
    if "size" in old:  # too large or locked when it was checked
        return (not new.get("missing")
                and all(name not in new or old.get(name) == new[name]
                        for name in ("size", "mtime")))
    return True  # nothing was known, and the owner accepts that


def manifest_of(root, contract, message_id, message):
    """Every product the contract names, the check scripts and the result message."""
    paths = {}
    for item in [*contract["criteria"], *contract["expected_outputs"]]:
        path = item.get("path")
        if item.get("kind") == "command_ok":
            path = find_script(root, item["command"])
        if path:
            paths.setdefault(path.replace("\\", "/"), path)
    entries = [file_entry(root, path) for path in paths.values()]
    if message_id is not None:
        entry = {"target": "message", "message_id": message_id, "sha256": ""}
        if message is None:
            entry["missing"] = True
        else:
            entry["sha256"] = text_digest(message.get("content"))
        entries.append(entry)
    return entries


def sources_of(root, contract):
    """The sources as they are now."""
    return [file_entry(root, ref["path"]) for ref in contract["source_refs"] if ref.get("path")]


def name_of(entry):
    return "message" if entry["target"] == "message" else entry["path"]


def changed_names(old, new):
    """Names of the products that are no longer what they were."""
    now = {name_of(entry).replace("\\", "/"): entry for entry in new}
    return [name_of(entry) for entry in old if not same_entry(
        entry, now.get(name_of(entry).replace("\\", "/"), {"missing": True}))]


# ---- a whole check

def verify(root, contract, message_id, message, born, isolate, runner, pick):
    """{rows: [{idx, kind, verdict, evidence}], manifest, sources}"""
    rows, seen = [], {}

    def add(kind, work):
        try:
            got = work()
        except Exception as error:  # a dropped disk must not leave the job checking for ever
            got = {"verdict": "unknown", "evidence": {
                "error": type(error).__name__, "detail": say(pick, "check.broken")}}
        rows.append({"idx": len(rows), "kind": kind, **got})

    def message_row(verdict):
        evidence = {"target": "message", "message_id": message_id}
        if message is None:
            evidence["detail"] = say(pick, "check.no_message")
            return {"verdict": "unknown", "evidence": evidence}
        evidence["sha256"] = text_digest(message.get("content"))
        if verdict == "unknown":
            evidence["detail"] = check.say(pick, "confirm")
        elif not str(message.get("content") or "").strip():
            evidence["detail"] = say(pick, "check.empty_message")
            verdict = "fail"
        return {"verdict": verdict, "evidence": evidence}

    for criterion in contract["criteria"]:
        kind = criterion["kind"]
        if kind == "command_ok":
            seen.clear()  # a command may rewrite files
            add(kind, lambda: check_command(root, criterion, isolate, runner, pick))
        elif criterion.get("path"):
            add(kind, lambda: check.check_one(root, criterion, born, pick, seen))
        else:
            add(kind, lambda: message_row("unknown"))
    asked_message = any(row["evidence"].get("target") == "message" for row in rows)
    for ref in contract["expected_outputs"]:
        if ref.get("path"):
            info = check.inspect(root, ref["path"], seen)
            if ref.get("required") is False and info["state"] == "missing":
                continue
            add("file_exists", lambda: _expected(root, ref, born, pick, seen))
        else:
            asked_message = True
            add("expected_message", lambda: message_row("pass"))
    if message is None and not asked_message:  # nothing could be delivered to the owner
        add("expected_message", lambda: message_row("pass"))
    sources = sources_of(root, contract)
    for ref, now in zip([ref for ref in contract["source_refs"] if ref.get("path")], sources):
        add("source_snapshot", lambda: _source(ref, now, pick))
    manifest = manifest_of(root, contract, message_id, message)
    digests = {name_of(entry).replace("\\", "/"): entry.get("sha256") for entry in manifest}
    for row in rows:
        evidence = row["evidence"]
        path = (evidence.get("path") or "").replace("\\", "/")
        if (row["verdict"] == "pass" and evidence.get("sha256") and path in digests
                and digests[path] != evidence["sha256"]):
            row["verdict"] = "unknown"
            evidence["detail"] = check.say(pick, "changed", path=path)
    return {"rows": rows, "manifest": manifest, "sources": sources}


def _expected(root, ref, born, pick, seen):
    def look(info, evidence):
        if ref.get("sha256") not in (None, UNAVAILABLE, info["sha256"]):
            evidence["detail"] = say(pick, "check.other_version", path=ref["path"])
            return {"verdict": "fail", "evidence": evidence}
        return None
    return check.check_file(root, ref["path"], born, pick, seen, look)


def _source(ref, now, pick):
    evidence = {key: value for key, value in now.items() if key not in ("target", "missing")}
    evidence["exists"] = not now.get("missing")
    pinned = ref.get("sha256")
    if now["sha256"] and pinned in (None, now["sha256"]):
        return {"verdict": "pass", "evidence": evidence}
    evidence["detail"] = say(pick, "check.source_changed", path=ref["path"])
    return {"verdict": "unknown", "evidence": evidence}


def pin(root, contract):
    """Fix what must not change later: check scripts and sources, as they are now."""
    for criterion in contract["criteria"]:
        if criterion["kind"] == "command_ok":
            criterion["checker_sha256"] = script_state(root, criterion["command"])[1]
    for ref in contract["source_refs"]:
        if ref.get("path") and not ref.get("sha256"):
            ref["sha256"] = check.inspect(root, ref["path"]).get("sha256") or UNAVAILABLE
    return contract
