"""A tiny test runner: each case prints one line; any failure makes the exit code 1."""
import os
import shutil
import sys
import tempfile
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "server"))
sys.dont_write_bytecode = True
for stream in (sys.stdout, sys.stderr):
    stream.reconfigure(encoding="utf-8", errors="replace")
CASES = []


class Skip(Exception):
    pass


def case(name):
    def keep(fn):
        CASES.append((name, fn))
        return fn
    return keep


def vi(a, b):
    return a


def en(a, b):
    return b


def same(got, want, note=""):
    assert got == want, "%s\n   got:  %r\n   want: %r" % (note, got, want)


def has(text, *parts):
    for p in parts:
        assert p in text, "missing %r in:\n%s" % (p, text)


def lacks(text, *parts):
    for p in parts:
        assert p not in text, "unexpected %r in:\n%s" % (p, text)


def raw(path):
    """Windows keeps some names for devices; with this prefix a test can still make such files."""
    return "\\\\?\\" + os.path.normpath(path) if os.name == "nt" else path


class Room:
    """A temporary folder."""

    def __init__(self):
        self.path = os.path.realpath(tempfile.mkdtemp(prefix="naota-files-"))

    def __call__(self, *parts):
        return os.path.join(self.path, *parts)

    def put(self, rel, data=""):
        path = self(rel)
        os.makedirs(os.path.dirname(raw(path)), exist_ok=True)
        with open(raw(path), "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def get(self, rel):
        with open(raw(self(rel)), "rb") as f:
            return f.read()

    def close(self):
        def force(fn, path, _):
            os.chmod(path, 0o700)
            fn(path)
        try:
            shutil.rmtree(raw(self.path), **({"onexc": force} if sys.version_info >= (3, 12) else {"onerror": force}))
        except OSError:
            pass


def link(target, path, folder=False):
    """Make a link, or a junction for folders on Windows; skip the case when not allowed."""
    try:
        os.symlink(target, path, target_is_directory=folder)
    except (OSError, NotImplementedError):
        if folder and os.name == "nt":
            import _winapi
            _winapi.CreateJunction(target, path)
        else:
            raise Skip("this machine cannot create links")


def main(after=lambda: None):
    only, bad, skipped = sys.argv[1:], 0, 0
    for name, fn in CASES:
        if only and not any(o in name for o in only):
            continue
        try:
            fn()
            print("ok    " + name)
        except Skip as e:
            skipped += 1
            print("SKIP  %s (%s)" % (name, e))
        except Exception:
            bad += 1
            print("FAIL  " + name)
            traceback.print_exc()
    print("%d cases, %d failed, %d skipped" % (len(CASES), bad, skipped))
    after()
    sys.stdout.flush()
    os._exit(1 if bad else 0)       # background threads of a broken case must not hold the exit
