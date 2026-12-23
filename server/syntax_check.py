"""Tell whether a change broke the syntax of a file. Never runs the code it reads."""
import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import warnings

try:
    import tomllib
except ImportError:     # Python 3.10
    tomllib = None

from fs_paths import NO_WINDOW

IN_PROCESS = 50_000     # characters; ast.parse holds the interpreter lock, so larger sources go outside
TIMEOUT = 15            # seconds for one outside check
_PY = ("import ast,sys\n"
       "try: ast.parse(sys.stdin.buffer.read().decode('utf-8'))\n"
       "except SyntaxError as e: print(e.lineno or 0, e.msg)\n"
       "except Exception: pass")


def _run(args, **kw):
    env = {k: v for k, v in os.environ.items() if k not in ("NODE_OPTIONS", "PYTHONSTARTUP")}
    try:
        return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT,
                              env=env, **NO_WINDOW, **kw)
    except (OSError, subprocess.SubprocessError):
        return None


def _python(text):
    if len(text) > IN_PROCESS:
        done = _run([sys.executable, "-I", "-W", "ignore", "-c", _PY], input=text.encode("utf-8", "replace"))
        line, _, msg = (done.stdout.decode("utf-8", "replace").strip() if done else "").partition(" ")
        return (int(line), msg) if line.isdigit() else None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            ast.parse(text)
    except SyntaxError as e:
        return e.lineno or 0, e.msg
    except (ValueError, RecursionError, MemoryError):
        pass
    return None


def _json(text):
    try:
        json.loads(text)
    except json.JSONDecodeError as e:
        return e.lineno, e.msg
    except (ValueError, RecursionError):
        pass
    return None


def _toml(text):
    try:
        tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        found = str(e).rpartition("(at line ")[2].split(",")[0]
        return int(found) if found.isdigit() else 0, str(e)
    except (ValueError, RecursionError):
        pass
    return None


def _javascript(text):
    node = shutil.which("node")
    if not node:
        return None
    with tempfile.TemporaryDirectory(prefix="naota-check-") as folder:
        worst = None
        # A script and a module have different rules; text that passes as either one is fine.
        for name in ("check.cjs", "check.mjs"):
            path = os.path.join(folder, name)
            with open(path, "w", encoding="utf-8", newline="", errors="replace") as f:
                f.write(text)
            done = _run([node, "--check", path], cwd=folder)
            if done is None or done.returncode == 0:
                return None
            lines = done.stderr.decode("utf-8", "replace").splitlines()
            where = next((s for s in lines if name + ":" in s), "").rpartition(":")[2]
            said = next((s.partition(": ")[2] for s in lines if s.startswith("SyntaxError")), "")
            if not said:
                return None
            worst = worst or (int(where) if where.isdigit() else 0, said)
        return worst


def fresh_error(name, before, after, yaml_load=None):
    """(line, message) when `after` has a syntax error and `before` had none, else None."""
    ext = name.lower().rpartition(".")[2]
    check = {"py": _python, "pyw": _python, "pyi": _python, "json": _json, "js": _javascript,
             "mjs": _javascript, "cjs": _javascript}.get(ext)
    if ext == "toml" and tomllib:
        check = _toml
    elif ext in ("yaml", "yml") and yaml_load:
        def check(text):
            try:
                yaml_load(text)
            except Exception as e:      # the reader is handed in, so its error type is unknown
                mark = getattr(e, "problem_mark", None)
                return (mark.line + 1 if mark else 0), str(getattr(e, "problem", None) or type(e).__name__)
            return None
    if not check:
        return None
    try:
        bad = check(after)
        return bad if bad and not check(before) else None
    except Exception:       # a checker that fails must never spoil an edit that is already done
        return None
