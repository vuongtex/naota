"""A tiny runner shared by the webhook tests: `python <file>`, exit 1 when a case fails."""
import os
import sys
import tempfile
import time
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server"))
CASES = []


def case(codes):
    def add(fn):
        CASES.append((codes, fn))
        return fn
    return add


def raises(kind, fn, *args, **kw):
    try:
        fn(*args, **kw)
    except kind as error:
        return error
    raise AssertionError(f"{kind.__name__} was not raised")


def run():
    only = sys.argv[1:]
    failed = count = 0
    for codes, fn in CASES:
        if only and not any(o in codes.split() or o == fn.__name__ for o in only):
            continue
        count += 1
        started = time.perf_counter()
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                fn(folder) if fn.__code__.co_argcount else fn()
        except Exception:
            failed += 1
            print(f"FAIL [{codes}] {fn.__name__}")
            traceback.print_exc()
        else:
            took = time.perf_counter() - started
            if "-v" in only or took > 3:
                print(f"ok   [{codes}] {fn.__name__} {took:.1f}s")
    print(f"{count - failed}/{count} passed")
    sys.exit(1 if failed else 0)
