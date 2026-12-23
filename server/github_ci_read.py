"""Reads out of a repository which commands check it. Nothing is run here.

When in doubt a step is left out: a check we miss still runs on GitHub, a step that installs,
deploys or needs a secret must never run on the owner's machine.
"""
import fnmatch
import json
import os
import re
import shlex
import sys


from github_common import NAME_CHARS

FILE_BYTES = 500_000         # read in under a second (thu_con_so.py); written by hand they stay far below
_SKIP = re.compile("|".join((
    # wants the whole machine, or puts things on it
    r"\b(sudo|doas|su -|systemctl|service|setx|reg add|chsh|launchctl)\b",
    r"\b(apt|apt-get|yum|dnf|apk|pacman|zypper|snap|brew|choco|winget|scoop|port|conda|mamba|gem|cpan|opam|rustup|sdk)\s+"
    r"(-\S+\s+)*(install|add|update|upgrade|remove|default|toolchain|component|target|-S)",
    r"\bpip[\d.]*\s+(-\S+\s+)*install\b", r"\bpipx?\s+(install|run)\b", r"\bpoetry\s+(install|add|self)\b",
    r"\b(easy_install|get-pip|ensurepip|corepack|nvm|pyenv|asdf|volta)\b", r"\bbundle\s+install\b",
    r"\b(cargo|go|dotnet tool|dotnet workload)\s+install\b", r"\bcomposer\s+global\b",
    r"\b(npm|pnpm|yarn|bun)\b[^\n|&;]*(\s-g\b|\s--global\b|\bglobal\s)", r"\b(npm|pnpm|yarn)\s+(link|login|adduser|token|config)\b",
    r"\b(npm|pnpm)\s+(i|install|add)\s+(-\S+\s+)*[@A-Za-z]", r"\byarn\s+add\b", r"\bplaywright\s+install\b",
    # fetches from elsewhere, signs in, sends away
    r"\b(curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|Start-BitsTransfer|aria2c)\b",
    r"\b(ssh|scp|sftp|rsync|ftp|lftp|ssh-keyscan|ssh-add)\b", r"\blogin\b", r"\bdocker(-compose)?\b", r"\bpodman\b",
    r"(^|[\s;&|(])(gh|aws|az|gcloud|gsutil|kubectl|helm|terraform|pulumi|ansible\S*|heroku|vercel|netlify|firebase|fly|flyctl|"
    r"wrangler|serverless|sls|railway|surge|doctl|twine|goreleaser|semantic-release|codecov|coveralls)(\s|$)",
    r"\bgit\s+(-\S+\s+)*(push|commit|tag|config|remote|clone|fetch|pull|checkout|reset|clean|submodule|merge|rebase)\b",
    r"(?<![-\w])(deploy|publish|release|upload|provision)(?!\w)", r"\bmvn\b[^\n]*\bdeploy\b",
    # only means something on the CI machine
    r"\bGITHUB_[A-Z]", r"\bRUNNER_[A-Z]", r"\bACTIONS_[A-Z]", r"\$\{\{", r"^\s*::", r"\bsecrets?\.",
    r"\brm\s+-\w*r\w*\s+(/|~|\$HOME)")), re.I | re.M)
_POSIX_ONLY = re.compile(r"\$[\w({]|`|'|\bexport\s|^\s*(if|for|while|case|set|source|test|\.)\s|\[ |<<|\bthen\b|/dev/", re.M)
_MAIN_ONLY = re.compile(r"github\.(ref|ref_name|base_ref|head_ref)\s*==|startsWith\(\s*github\.ref|ref_type|"
                        r"event_name\s*==\s*'(?!pull_request')|\bsecrets\.|github\.(actor|repository\w*)\s*==|^\W*false\W*$")
_SYSTEMS = (("linux", ("ubuntu", "linux", "debian")), ("windows", ("windows",)), ("macos", ("macos", "mac-")))
_PATTERN_BRANCH = "naota/viec"           # what a branch of ours looks like to a branch filter


def this_system():
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


def read_text(path, limit=FILE_BYTES):
    try:
        with open(path, "rb") as handle:
            return handle.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else [] if value is None else [value]


def _runs_for_us(events):
    """Does the file run for a pull request, or for a push to a branch like ours?"""
    if not isinstance(events, dict):
        names = {str(e) for e in _list(events)}
        return bool(names & {"push", "pull_request", "pull_request_target"})
    for name in ("pull_request", "pull_request_target"):
        if name in events:
            types = _list(_dict(events[name]).get("types"))
            if not types or {"opened", "synchronize", "reopened"} & {str(t) for t in types}:
                return True
    if "push" not in events:
        return False
    push = _dict(events["push"])

    def hits(patterns):
        return any(fnmatch.fnmatchcase(_PATTERN_BRANCH, str(p).replace("**", "*")) for p in _list(patterns)
                   if "/" in str(p) or "**" in str(p))
    if "branches" in push:
        return hits(push["branches"])
    if "branches-ignore" in push:
        return not hits(push["branches-ignore"])
    return "tags" not in push and "tags-ignore" not in push


def _system_of(label):
    text = str(label).lower()
    return next((name for name, words in _SYSTEMS if any(w in text for w in words)), "")


def _fits_machine(job, system):
    """False only when every machine the job names is certainly another system."""
    labels = job.get("runs-on")
    labels = _list(labels.get("labels")) if isinstance(labels, dict) else _list(labels)
    matrix = _dict(_dict(job.get("strategy")).get("matrix"))
    choices = [labels]
    for label in labels:
        found = re.fullmatch(r"\s*\$\{\{\s*matrix\.([\w-]+)(?:\.([\w-]+))?\s*\}\}\s*", str(label))
        if found:
            key, sub = found.groups()
            values = _list(matrix.get(key)) + [i[key] for i in _list(matrix.get("include")) if key in _dict(i)]
            choices = [_list(_dict(v).get(sub) if sub else v) for v in values] or [[]]
    for choice in choices:
        known = {s for s in map(_system_of, choice) if s}
        if not known or system in known:
            return True
    return False


def _condition_allows(text, system):
    text = str(text if text is not None else "")
    found = re.search(r"(?:runner|matrix)\.\w+\s*(==|!=)\s*'([^']+)'", text)
    wanted = _system_of(found.group(2)) if found else ""
    if wanted and (wanted == system) != (found.group(1) == "=="):
        return False
    if re.search(r"\bfailure\(\)|\bcancelled\(\)", text) and "!" not in text:
        return False
    return not _MAIN_ONLY.search(text) or "'pull_request'" in text


def _literals(env, run):
    """(plain values, may the step run): a value only CI knows stops a step that uses it."""
    out, secret = {}, False
    for key, value in _dict(env).items():
        text = "" if value is None else str(value).lower() if isinstance(value, bool) else str(value)
        if "${{" in text:
            secret = secret or "secrets." in text or bool(re.search(rf"\b{re.escape(str(key))}\b", run))
        elif re.fullmatch(r"[A-Za-z_]\w*", str(key)) and not re.search(r"[\r\n\"%]", text):
            out[str(key)] = text
    return out, not secret


def _in_folder(folder, run, env, system):
    windows = system == "windows"
    lines = []
    if folder:
        lines.append(f'cd /d "{folder.replace("/", chr(92))}" || exit /b 1' if windows
                     else f"cd {shlex.quote(folder)} || exit 1")
    lines += [f'set "{k}={v}"' if windows else f"export {k}={shlex.quote(v)}" for k, v in env.items()]
    return "\n".join([*lines, run])


def _steps(doc, system):
    """(name, folder, run, whole command, usable) of every shell step for this machine."""
    file_run = _dict(_dict(doc.get("defaults")).get("run"))
    for job in _dict(doc.get("jobs")).values():
        job = _dict(job)
        if not _fits_machine(job, system) or not _condition_allows(job.get("if"), system):
            continue
        job_run = {**file_run, **_dict(_dict(job.get("defaults")).get("run"))}
        for step in _list(job.get("steps")):
            step = _dict(step)
            run = step.get("run")
            if not isinstance(run, str) or not run.strip() or not _condition_allows(step.get("if"), system):
                continue
            run = run.strip("\n").rstrip()
            shell = str(step.get("shell") or job_run.get("shell") or "").split()
            shell = os.path.basename(shell[0]).lower() if shell else ""
            if shell in ("cmd", "powershell", "pwsh") and system != "windows":
                continue
            folder = str(step.get("working-directory") or job_run.get("working-directory") or "").strip()
            folder = os.path.normpath(folder).replace("\\", "/") if folder and "${{" not in folder else folder
            env, usable = _literals({**_dict(doc.get("env")), **_dict(job.get("env")), **_dict(step.get("env"))}, run)
            if shell in ("powershell", "pwsh") and not re.search(r'["%\n]', run):
                run, shell = f'{shell} -NoProfile -NonInteractive -Command "{run}"', "cmd"
            odd = (shell not in ("", "bash", "sh", "cmd") or job.get("services") or job.get("container")
                   or step.get("continue-on-error") or job.get("continue-on-error")
                   or "${{" in folder or re.search(r'^(/|\.\.|\w:)|["%\n]', folder)
                   or (system == "windows" and shell != "cmd" and _POSIX_ONLY.search(run)))
            folder = "" if folder == "." else folder
            title = str(step.get("name") or "")
            usable = usable and not odd and not _SKIP.search(run) and not _SKIP.search(title)
            yield title or run, folder, run, _in_folder(folder, run, env, system), usable


def _project_checks(root, system):
    """(name, run, pattern that shows CI already does it) from the usual project files."""
    package = read_text(os.path.join(root, "package.json"))
    try:
        package = _dict(json.loads(package)) if package else {}
    except ValueError:
        package = {}
    tool = str(package.get("packageManager") or "").split("@")[0]
    for lock, name in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn")):
        if tool not in ("npm", "pnpm", "yarn") and os.path.isfile(os.path.join(root, lock)):
            tool = name
    tool = tool if tool in ("npm", "pnpm", "yarn") else "npm"
    for script in ("build", "lint", "test", "typecheck"):
        body = _dict(package.get("scripts")).get(script)
        if isinstance(body, str) and body.strip() and not _SKIP.search(body) and "no test specified" not in body:
            run = f"{tool} {script}" if script == "test" else f"{tool} run {script}"
            yield run, run, rf"\b(npm|pnpm|yarn)\s+(-\S+\s+)*(run\s+|run-script\s+)?{script}\b(?![-:])"
    has_python = any(os.path.isfile(os.path.join(root, f)) for f in (
        "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "tox.ini", "pytest.ini", "Pipfile"))
    if has_python and any(os.path.isdir(os.path.join(root, d)) for d in ("tests", "test")):
        yield "pytest", f"{'python' if system == 'windows' else 'python3'} -m pytest -q", r"\b(pytest|tox|nox|unittest)\b"
    for name in ("GNUmakefile", "makefile", "Makefile"):
        text = read_text(os.path.join(root, name))
        for target, recipe in re.findall(r"^(test|check|lint|typecheck)[ \t]*:(?!=)[^\n]*\n((?:\t[^\n]*\n?)*)", text, re.M):
            if not _SKIP.search(recipe):
                yield f"make {target}", f"make {target}", rf"\bmake\s+(-\S+\s+)*{target}\b"
        if text:
            break


def suggest_checks(root, yaml_load, system=None):
    """KT2: [{"name", "run"}], CI first. Never runs anything, never raises."""
    system, out, seen = system or this_system(), [], []
    try:
        folder = os.path.join(root, ".github", "workflows")
        names = sorted(n for n in os.listdir(folder) if n.endswith((".yml", ".yaml"))) if os.path.isdir(folder) else []
        for name in names:
            try:
                doc = yaml_load(read_text(os.path.join(folder, name)))
                events = doc.get("on", doc.get(True))
                steps = list(_steps(doc, system)) if _runs_for_us(events) else []
            except Exception:                    # a file CI cannot read either: the others still count
                continue
            for title, place, run, whole, usable in steps:
                if usable:
                    out.append({"name": title.strip().splitlines()[0][:NAME_CHARS], "run": whole})
                if usable or "secrets." in run:
                    seen.append((place, run))
        for title, run, done in _project_checks(root, system):
            if not any(re.search(done, text) for _place, text in seen):
                out.append({"name": title[:NAME_CHARS], "run": run})
    except Exception:
        pass
    unique = {}
    for item in out:
        unique.setdefault(item["run"], item)
    return list(unique.values())
