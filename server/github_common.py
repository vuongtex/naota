"""Pieces every GitHub part shares: the two error types, name checks, processes, safe files."""
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time

WINDOWS = os.name == "nt"
MARK = "[Naota GitHub]"          # opens every turn Naota starts by itself
# Every number chosen here and elsewhere has its reason in the table of quyet-dinh.md.
TAIL_CHARS = 6000                # imposed: what a fix turn gets of a failing output
NAME_CHARS = 80                  # imposed: name of a check command
FIELD_CHARS = 500                # imposed: one text field of a finding
ERROR_CHARS = 751                # the longest thing git says with the longest repository address (thu_con_so.py)
TURN_CHARS = 32_767              # Windows takes no longer command line, and some engines get their turn on it
LISTED = 5                       # items of two lines each that fit the chat of a phone
FRESH_S = 60                     # s an answer of GitHub may be used again
BUSY_WAITS = (0.1, 0.4, 1.6)     # s before trying again what someone else holds for a moment


class HubError(Exception):
    """The one error whose text is already translated and safe to show."""

    def __init__(self, message, code="", data=None):
        super().__init__(message)
        self.code = code
        self.data = data or {}


class GitHubError(Exception):
    """GitHub said no (status) or could not be reached (status 0)."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


_OWNER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")            # GitHub allows 39 and, on company plans, more
_REPO = re.compile(r"[A-Za-z0-9._][A-Za-z0-9._-]{0,99}")       # GitHub: 100
_BRANCH = re.compile(r"[^\x00-\x20\x7f~^:?*\[\\]{1,200}")


def valid_repo(name):
    owner, slash, repo = str(name or "").partition("/")
    return bool(slash and _OWNER.fullmatch(owner) and _REPO.fullmatch(repo)
                and repo not in (".", "..") and ".." not in repo)


def valid_branch(name):
    name = str(name or "")
    if not _BRANCH.fullmatch(name) or name[0] in "-/" or name[-1] in "/." or name == "@":
        return False
    if ".." in name or "//" in name or "@{" in name:
        return False
    return not any(part.startswith(".") or part.endswith(".lock") for part in name.split("/"))


def session_key(sid):
    """The first 8 letters and digits of a chat id: part of folder and branch names."""
    return "".join(c for c in str(sid) if c.isascii() and c.isalnum())[:8].lower() or "chat"


def plain_env(clean_env, base=None):
    """The machine's environment without secrets and without anything that steers git elsewhere."""
    env = dict(clean_env(dict(os.environ if base is None else base)))
    keep = ("GIT_SSL", "GIT_SSH", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM", "GIT_EXEC_PATH")
    for key in list(env):
        if key.upper().startswith("GIT_") and not key.upper().startswith(keep):
            del env[key]
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_PAGER="cat", GIT_EDITOR="true")
    return env


def _kill_tree(proc):
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (OSError, ProcessLookupError):
            pass
    try:
        proc.kill()
    except OSError:
        pass
    proc.wait()


def _text(handle, tail):
    if tail:
        size = handle.seek(0, os.SEEK_END)
        handle.seek(max(0, size - tail))
    else:
        handle.seek(0)
    return handle.read().decode("utf-8", "replace")


def run_process(argv, cwd, env, timeout, data=None, merge=False, tail=0):
    """Run to the end or kill the whole tree. Returns (code, out, err, timed_out).

    Output goes to files, not pipes: a grandchild that keeps a pipe open can then never hang us.
    """
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err, tempfile.TemporaryFile() as src:
        if data is not None:
            src.write(data if isinstance(data, bytes) else data.encode("utf-8"))
            src.seek(0)
        extra = {"creationflags": 0x08000000 | 0x00000200} if WINDOWS else {"start_new_session": True}
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdin=src if data is not None else subprocess.DEVNULL,
                                stdout=out, stderr=out if merge else err, **extra)
        late = False
        try:
            proc.wait(timeout=max(0, timeout))
        except subprocess.TimeoutExpired:
            late = True
            _kill_tree(proc)
        except BaseException:
            _kill_tree(proc)
            raise
        return proc.returncode, _text(out, tail), "" if merge else _text(err, tail), late


def when_free(job):
    """Windows refuses to move what someone reads right now, a virus scanner mostly."""
    for wait in BUSY_WAITS:
        try:
            return job()
        except PermissionError:
            time.sleep(wait)
    return job()


def listed(items):
    """The first few, and how many more there are."""
    items = list(items)
    return ", ".join(items[:LISTED]) + (f" +{len(items) - LISTED}" if len(items) > LISTED else "")


def write_atomic(path, text):
    """All of the text or none of it, even when the machine stops half way."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".tmp-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        when_free(lambda: os.replace(temp, path))
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def inside(path, root):
    """True when path, links followed, is strictly below root."""
    real, top = os.path.realpath(path), os.path.realpath(root)
    try:
        return real != top and os.path.commonpath([os.path.normcase(real), os.path.normcase(top)]) == os.path.normcase(top)
    except ValueError:
        return False


def remove_tree(path, root):
    """Delete a folder of ours; anything whose real place is outside root is left alone."""
    if not os.path.lexists(path):
        return True
    if os.path.islink(path) or not inside(path, root):
        return False

    def unlock(func, target, _info):
        try:                              # git marks its files read-only on Windows
            os.chmod(target, stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if os.path.isdir(target) else 0))
            func(target)
        except OSError:
            pass
    shutil.rmtree(path, **({"onexc": unlock} if sys.version_info >= (3, 12) else {"onerror": unlock}))
    return not os.path.exists(path)


def load_json(text, kind):
    try:
        value = json.loads(text) if text else None
    except (TypeError, ValueError):
        value = None
    return value if isinstance(value, kind) else kind()


def number(value):
    """A stored number, or 0 for anything else (hand edited files hold all sorts of things)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        return 0
    return value
